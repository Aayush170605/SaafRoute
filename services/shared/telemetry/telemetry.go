// Package telemetry sends traces and numbers to Grafana (CP-20). The Python services do the same in
// services/shared/telemetry.py.
//
// Nothing is sent unless OTEL_EXPORTER_OTLP_TRACES_ENDPOINT and OTEL_EXPORTER_OTLP_METRICS_ENDPOINT are set. What we
// write down is chosen by hand and never holds a place, a person or an email address.
package telemetry

import (
	"context"
	"log/slog"
	"os"
	"time"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetrichttp"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp"
	"go.opentelemetry.io/otel/propagation"
	"go.opentelemetry.io/otel/sdk/metric"
	"go.opentelemetry.io/otel/sdk/resource"
	"go.opentelemetry.io/otel/sdk/trace"
)

// Seconds are the borders of the groups that request times are counted in. They are close together where most of ours are.
var Seconds = []float64{.002, .005, .01, .015, .02, .03, .05, .075, .1, .2, .5, 1, 2, 5, 10}

// Start returns a function that sends what is left. Call it before the program ends.
//
// A problem here is only written to the log. Watching the service must never stop the service.
func Start(ctx context.Context, service string) func() {
	otel.SetTextMapPropagator(propagation.TraceContext{}) // one header, "traceparent", joins the services into one picture
	otel.SetErrorHandler(otel.ErrorHandlerFunc(func(err error) { slog.Debug("telemetry", "error", err) }))
	host := os.Getenv("HOSTNAME") // in Kubernetes the name of this copy
	if host == "" {
		host, _ = os.Hostname()
	}
	about := resource.NewSchemaless(attribute.String("service.name", service), attribute.String("service.instance.id", host))
	var stops []func(context.Context) error
	if os.Getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT") != "" {
		if to, err := otlptracehttp.New(ctx); err != nil {
			slog.Warn("no traces", "error", err)
		} else {
			traces := trace.NewTracerProvider(trace.WithBatcher(to), trace.WithResource(about))
			otel.SetTracerProvider(traces)
			stops = append(stops, traces.Shutdown)
		}
	}
	if os.Getenv("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT") != "" {
		if to, err := otlpmetrichttp.New(ctx); err != nil {
			slog.Warn("no numbers", "error", err)
		} else {
			numbers := metric.NewMeterProvider(metric.WithReader(metric.NewPeriodicReader(to, metric.WithInterval(10*time.Second))), metric.WithResource(about))
			otel.SetMeterProvider(numbers)
			stops = append(stops, numbers.Shutdown)
		}
	}
	return func() {
		ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		for _, stop := range stops {
			_ = stop(ctx)
		}
	}
}
