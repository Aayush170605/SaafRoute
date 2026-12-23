package api

import (
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"sync/atomic"
	"testing"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/propagation"
	"go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/sdk/trace/tracetest"
)

// hangsUp is a service that answers its first request, and hangs up on the next one without a word. That is what a copy
// does when it is stopped just as we use a connection that was open.
func hangsUp(t *testing.T) (*url.URL, *atomic.Int32) {
	t.Helper()
	var asked atomic.Int32
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	server := &http.Server{Handler: http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		body, _ := io.ReadAll(q.Body)
		if asked.Add(1) == 2 {
			line, _, _ := w.(http.Hijacker).Hijack()
			_ = line.Close()
			return
		}
		_, _ = w.Write(body)
	})}
	go func() { _ = server.Serve(listener) }()
	t.Cleanup(func() { _ = server.Close() })
	u, _ := url.Parse("http://" + listener.Addr().String())
	return u, &asked
}

func TestASearchIsSentAgainIfAServiceHangsUp(t *testing.T) {
	w := start(t)
	service, asked := hangsUp(t)
	w.config.Recommendation = service
	w.Server.Config.Handler = w.config.Handler()
	for i := range 2 {
		r, err := http.Post(w.URL+"/api/routes", "application/json", strings.NewReader(`{"trip":1}`))
		if err != nil {
			t.Fatal(err)
		}
		body, _ := io.ReadAll(r.Body)
		if r.StatusCode != 200 || string(body) != `{"trip":1}` {
			t.Errorf("request %d: %d %s", i+1, r.StatusCode, body)
		}
	}
	if asked.Load() != 3 {
		t.Errorf("the service was asked %d times, want 3", asked.Load())
	}
}

func TestAnEmailIsNeverSentAgainByItself(t *testing.T) {
	w := start(t)
	service, asked := hangsUp(t)
	w.config.Recommendation = service
	w.Server.Config.Handler = w.config.Handler()
	send := func() int {
		q, _ := http.NewRequest("POST", w.URL+"/api/me/send-route", strings.NewReader(`{}`))
		q.Header.Set("Authorization", "Bearer "+token(good("ravi", "user")))
		q.Header.Set("Content-Type", "application/json")
		r, err := http.DefaultClient.Do(q)
		if err != nil {
			t.Fatal(err)
		}
		_, _ = io.Copy(io.Discard, r.Body)
		return r.StatusCode
	}
	if a, b := send(), send(); a != 200 || b != 503 || asked.Load() != 2 {
		t.Errorf("got %d and %d, and the service was asked %d times. Want 200, 503 and 2", a, b, asked.Load())
	}
}

func TestOneNumberJoinsTheLogAndTheTraceAndOutsidersCannotChooseIt(t *testing.T) {
	seen := tracetest.NewSpanRecorder()
	otel.SetTracerProvider(trace.NewTracerProvider(trace.WithSpanProcessor(seen)))
	otel.SetTextMapPropagator(propagation.TraceContext{})
	w := start(t)
	q, _ := http.NewRequest("GET", w.URL+"/api/places?q=my+secret+home", nil)
	q.Header.Set("traceparent", "00-11111111111111111111111111111111-2222222222222222-01")
	r, err := http.DefaultClient.Do(q)
	if err != nil {
		t.Fatal(err)
	}
	id, passed := r.Header.Get("X-Request-ID"), w.got[0].Header
	if len(id) != 32 || strings.HasPrefix(id, "1111") || passed.Get("X-Request-ID") != id || !strings.Contains(passed.Get("traceparent"), id) {
		t.Errorf("id %q, passed on %v", id, passed)
	}
	names := map[string]bool{}
	for _, s := range seen.Ended() {
		names[s.Name()] = true
		for _, a := range s.Attributes() {
			if strings.Contains(a.Value.Emit(), "secret") {
				t.Errorf("%s holds what someone searched for: %v", s.Name(), a)
			}
		}
	}
	for _, want := range []string{"GET /api/places", "check sign-in", "count requests", "ask environment"} {
		if !names[want] {
			t.Errorf("no step called %q in %v", want, names)
		}
	}
}
