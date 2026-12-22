package main

import (
	"context"
	"log/slog"
	"strings"
	"time"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	otelcodes "go.opentelemetry.io/otel/codes"
	"go.opentelemetry.io/otel/metric"
	"go.opentelemetry.io/otel/propagation"
	"go.opentelemetry.io/otel/trace"
	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/metadata"
	"google.golang.org/grpc/status"

	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/shared/telemetry"
)

var meter = otel.Meter("saafroute")

// The numbers this service shows in Grafana. Until telemetry starts, recording them does nothing.
var numbers = struct {
	times metric.Float64Histogram
	delay metric.Float64Gauge
}{
	times: must(meter.Float64Histogram("rpc.server.duration", metric.WithUnit("s"), metric.WithExplicitBucketBoundaries(telemetry.Seconds...))),
	delay: must(meter.Float64Gauge("saafroute.costs.delay", metric.WithUnit("s"), metric.WithDescription("From 'costs are ready' until this copy used them"))),
}

func must[T any](v T, err error) T {
	if err != nil {
		panic(err) // only if a name above is wrong, so every test would notice
	}
	return v
}

// describe reports which costs this copy uses and how old the air reading in them is.
func describe(store *costs.Store) {
	_, _ = meter.Int64ObservableGauge("saafroute.costs.version", metric.WithInt64Callback(func(_ context.Context, o metric.Int64Observer) error {
		o.Observe(store.Current().Version)
		return nil
	}))
	_, _ = meter.Float64ObservableGauge("saafroute.air.age", metric.WithUnit("s"), metric.WithFloat64Callback(func(_ context.Context, o metric.Float64Observer) error {
		if at, err := time.Parse(time.RFC3339, store.Current().PM25Time); err == nil {
			o.Observe(time.Since(at).Seconds())
		}
		return nil
	}))
}

// watch adds a trace, a time and a log line to every request, with the number the gateway gave it. Never the start or end.
func watch() grpc.UnaryServerInterceptor {
	return func(ctx context.Context, request any, call *grpc.UnaryServerInfo, next grpc.UnaryHandler) (any, error) {
		if strings.HasPrefix(call.FullMethod, "/grpc.health") {
			return next(ctx, request)
		}
		began, id, from := time.Now(), "-", propagation.MapCarrier{}
		if head, ok := metadata.FromIncomingContext(ctx); ok {
			if got := head.Get("x-request-id"); len(got) == 1 {
				id = got[0]
			}
			if got := head.Get("traceparent"); len(got) == 1 {
				from["traceparent"] = got[0]
			}
		}
		ctx, step := otel.Tracer("saafroute").Start(otel.GetTextMapPropagator().Extract(ctx, from), "FindRoutes", trace.WithSpanKind(trace.SpanKindServer))
		defer step.End()
		reply, err := next(ctx, request)
		code, took := status.Code(err), time.Since(began)
		facts := attribute.String("rpc.grpc.status_code", code.String())
		step.SetAttributes(facts, attribute.String("request_id", id))
		if code == codes.Internal || code == codes.Unavailable || code == codes.Unknown {
			step.SetStatus(otelcodes.Error, "")
		}
		numbers.times.Record(ctx, took.Seconds(), metric.WithAttributes(facts))
		slog.Info("request", "request_id", id, "call", call.FullMethod, "code", code.String(), "ms", took.Milliseconds())
		return reply, err
	}
}
