// Package feed listens to Kafka for "new road costs are ready" (CP-18).
package feed

import (
	"context"
	"encoding/json"
	"log/slog"
	"time"

	"github.com/twmb/franz-go/pkg/kgo"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/propagation"
)

const Topic = "roads.costs"

// News says that a version is ready. It has only the number. The costs themselves are 6 MB and wait in Redis.
type News struct {
	Version int64
	Made    time.Time // when it was written down, so we can measure the whole delay
	trace   string
}

// Join connects our work to the picture that the environment service started.
func (n News) Join(ctx context.Context) context.Context {
	return otel.GetTextMapPropagator().Extract(ctx, propagation.MapCarrier{"traceparent": n.trace})
}

// Listen sends news until ctx ends. If Kafka stops, it waits and keeps trying, and routes keep working on the old costs.
//
// Every copy of the routing service needs every message, so there is no consumer group here: a group would share the
// messages out between the copies. Each copy starts at the last message, which may be news that came while it was starting.
func Listen(ctx context.Context, brokers []string, news chan<- News) {
	kafka, err := kgo.NewClient(kgo.SeedBrokers(brokers...), kgo.ConsumeTopics(Topic),
		kgo.ConsumeResetOffset(kgo.NewOffset().AtEnd().Relative(-1)), kgo.UnknownTopicRetries(-1),
		kgo.RetryBackoffFn(func(tries int) time.Duration { return min(time.Duration(tries)*250*time.Millisecond, 2*time.Second) }))
	if err != nil {
		slog.Error("Kafka settings are wrong, so new costs arrive later", "error", err)
		return
	}
	defer kafka.Close()
	down := false
	for ctx.Err() == nil {
		got := kafka.PollFetches(ctx)
		if err := got.Err0(); err != nil && ctx.Err() == nil {
			if !down {
				slog.Warn("no news from Kafka. Keeping the road costs we have", "error", err)
				down = true
			}
			select {
			case <-ctx.Done():
			case <-time.After(time.Second):
			}
			continue
		}
		var newest *News // if several arrive together, only the last one matters
		got.EachRecord(func(r *kgo.Record) {
			if n, ok := read(r); ok {
				newest = &n
			}
		})
		if newest == nil {
			continue
		}
		down = false
		select {
		case news <- *newest:
		case <-ctx.Done():
		}
	}
}

func read(r *kgo.Record) (News, bool) {
	var m struct {
		Made time.Time
		Data struct{ Version int64 }
	}
	if err := json.Unmarshal(r.Value, &m); err != nil || m.Data.Version <= 0 {
		slog.Warn("a message we can't read was skipped", "offset", r.Offset)
		return News{}, false
	}
	n := News{Version: m.Data.Version, Made: m.Made}
	for _, h := range r.Headers {
		if h.Key == "traceparent" {
			n.trace = string(h.Value)
		}
	}
	return n, true
}
