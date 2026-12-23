// Package api is the only door to SaafRoute. It checks who is asking, counts requests and passes them on.
package api

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"math"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/codes"
	"go.opentelemetry.io/otel/metric"
	"go.opentelemetry.io/otel/propagation"
	"go.opentelemetry.io/otel/trace"

	"github.com/Aayush170605/SaafRoute/services/gateway/auth"
	"github.com/Aayush170605/SaafRoute/services/gateway/limit"
	"github.com/Aayush170605/SaafRoute/services/shared/telemetry"
)

var times, _ = otel.Meter("saafroute").Float64Histogram("http.server.request.duration", metric.WithUnit("s"),
	metric.WithDescription("How long a request took"), metric.WithExplicitBucketBoundaries(telemetry.Seconds...))

// step is one bar in the picture of a request in Grafana.
func step(ctx context.Context, name string, kind trace.SpanKind) (context.Context, trace.Span) {
	return otel.Tracer("saafroute").Start(ctx, name, trace.WithSpanKind(kind))
}

type access int

const (
	anyone   access = iota // signed in or not. But a bad token is always refused
	member                 // has the role "user"
	reviewer               // has the role "reviewer"
)

const (
	PerMinute  = 60 // for each person (start value)
	biggest    = 16 << 10
	giveUp     = 10 * time.Second
	thinking   = 25 * time.Second // a language model needs longer
	needsEmail = true
)

// rule is one line of the public API.
type rule struct {
	call   string
	who    access
	to     *url.URL
	most   int // allowed each hour, on top of the limit per minute. 0: no extra limit
	email  bool
	repeat bool // a POST that changes nothing, so it is safe to send again if a service stops halfway
	slow   bool // waits for a language model
}

type Config struct {
	Recommendation, Environment, Agents *url.URL
	Tokens                              *auth.Checker // nil: signing in is switched off
	Shared                              limit.Limiter // Redis. nil: count in memory
	Memory                              *limit.Memory
	Issuer, Client                      string // told to the web page, so it knows where to sign in
	Web                                 string // folder with the finished page. Empty: don't serve it
	PerMinute                           int    // requests each person may make. The load test needs more than a person does
	// TestInbox is set only when no email can reach a real person: a test program catches them all, and this is its
	// address. Then an unconfirmed address is safe to "send" to. Empty: email is real, so addresses must be confirmed.
	TestInbox string
	// DatabasePage is a ready-made program that shows our tables and can only read them. start.sh sets it on a laptop. nil: there is
	// no such page. Never set it on a public server.
	DatabasePage *url.URL
}

func (c *Config) rules() []rule {
	r, e, a := c.Recommendation, c.Environment, c.Agents
	return []rule{
		{call: "POST /api/routes", who: anyone, to: r, repeat: true},
		{call: "GET /api/me/preferences", who: member, to: r},
		{call: "PUT /api/me/preferences", who: member, to: r},
		{call: "POST /api/me/send-route", who: member, to: r, most: 5, email: needsEmail},
		{call: "GET /api/places", who: anyone, to: e},
		{call: "GET /api/best-time", who: anyone, to: e},
		{call: "GET /api/incidents", who: anyone, to: e},
		{call: "POST /api/reports", who: member, to: e, most: 10},
		{call: "GET /api/incidents/waiting", who: reviewer, to: e},
		{call: "POST /api/incidents/{id}/approve", who: reviewer, to: e},
		{call: "POST /api/incidents/{id}/reject", who: reviewer, to: e},
		{call: "POST /api/incidents/{id}/end", who: reviewer, to: e},
		// The free plan of the language model allows 100 questions a day for everyone together
		{call: "POST /api/assistant", who: member, to: a, most: 20, slow: true},
		{call: "POST /api/notices", who: reviewer, to: a, most: 20},
		{call: "GET /api/notices", who: reviewer, to: a},
	}
}

// Handler builds the whole gateway.
func (c *Config) Handler() http.Handler {
	mux := http.NewServeMux()
	proxies := map[*url.URL]*httputil.ReverseProxy{c.Recommendation: proxy(c.Recommendation), c.Environment: proxy(c.Environment), c.Agents: proxy(c.Agents)}
	for _, r := range c.rules() {
		mux.Handle(r.call, c.guard(r, proxies[r.to]))
	}
	mux.HandleFunc("GET /api/config", c.config)
	mux.HandleFunc("GET /api/ready", c.ready)
	mux.HandleFunc("GET /api/alive", func(w http.ResponseWriter, _ *http.Request) { write(w, 200, map[string]bool{"alive": true}) })
	mux.HandleFunc("/api/", func(w http.ResponseWriter, _ *http.Request) { refuse(w, 404, "There is nothing here.") })
	if c.DatabasePage != nil {
		mux.Handle("/database/", tables(c.DatabasePage))
	}
	if c.Web != "" {
		mux.Handle("/", page(c.Web))
	}
	return c.outer(mux)
}

type key int

const (
	requestKey key = iota
	userKey
	emailKey
	repeatKey
)

var realID = regexp.MustCompile(`^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$`)

// guard does the four checks, in this order: token, limit, role, then what this call needs.
func (c *Config) guard(r rule, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		checking, checked := step(q.Context(), "check sign-in", trace.SpanKindInternal)
		user, problem := c.user(q.WithContext(checking))
		checked.End()
		who := "guest:" + address(q)
		if user != nil {
			who = "user:" + user.ID
		}
		if ok := c.allow(w, q, "minute:"+who, c.PerMinute, time.Minute, false); !ok {
			return
		}
		switch {
		case errors.Is(problem, auth.ErrKeysUnavailable):
			refuse(w, 503, "Sign-in isn't available right now. Try again in a moment.")
			return
		case problem != nil:
			slog.Info("token refused", "request_id", q.Context().Value(requestKey), "reason", problem)
			w.Header().Set("WWW-Authenticate", `Bearer error="invalid_token"`)
			refuse(w, 401, "Your sign-in has ended. Sign in again.")
			return
		case r.who != anyone && user == nil:
			w.Header().Set("WWW-Authenticate", "Bearer")
			refuse(w, 401, "Sign in first.")
			return
		case r.who == member && !user.Has("user"), r.who == reviewer && !user.Has("reviewer"):
			refuse(w, 403, "Your account can't do this.")
			return
		}
		if id := q.PathValue("id"); id != "" && !realID.MatchString(id) {
			refuse(w, 404, "There is no such report.")
			return
		}
		ctx := q.Context()
		if r.email {
			if user.Email == "" || (!user.EmailVerified && c.TestInbox == "") {
				refuse(w, 403, "Confirm your email address first. Sign out and in again, and we send you a message.")
				return
			}
			ctx = context.WithValue(ctx, emailKey, user.Email)
		}
		// Strict: if we can't count, refuse. Sending unlimited email is worse than sending none.
		if r.most > 0 && !c.allow(w, q, strings.ReplaceAll(r.call, " ", ":")+":"+user.ID, r.most, time.Hour, true) {
			return
		}
		if user != nil {
			ctx = context.WithValue(ctx, userKey, user.ID)
		}
		patience := giveUp
		if r.slow {
			patience = thinking
		}
		ctx, cancel := context.WithTimeout(ctx, patience)
		defer cancel()
		if r.repeat {
			ctx = context.WithValue(ctx, repeatKey, true)
		}
		name := map[*url.URL]string{c.Recommendation: "ask recommendation", c.Environment: "ask environment", c.Agents: "ask agents"}[r.to]
		ctx, asking := step(ctx, name, trace.SpanKindClient)
		defer asking.End()
		q = q.WithContext(ctx)
		q.Body = http.MaxBytesReader(w, q.Body, biggest)
		if r.repeat { // keep a copy of the body, or it could be sent only once
			body, err := io.ReadAll(q.Body)
			if err != nil {
				unreadable(w, q, err)
				return
			}
			q.GetBody = func() (io.ReadCloser, error) { return io.NopCloser(bytes.NewReader(body)), nil }
			q.Body, _ = q.GetBody()
		}
		next.ServeHTTP(w, q)
	})
}

// user returns nil and no error for a guest.
func (c *Config) user(q *http.Request) (*auth.User, error) {
	header := q.Header.Get("Authorization")
	if header == "" {
		return nil, nil
	}
	kind, token, _ := strings.Cut(header, " ")
	if !strings.EqualFold(kind, "Bearer") || token == "" || c.Tokens == nil {
		return nil, errors.New("not a token we can check")
	}
	return c.Tokens.Check(q.Context(), token)
}

func (c *Config) allow(w http.ResponseWriter, q *http.Request, name string, most int, window time.Duration, strict bool) bool {
	ctx, counting := step(q.Context(), "count requests", trace.SpanKindInternal)
	defer counting.End()
	ok, wait, err := false, time.Duration(0), error(nil)
	if c.Shared != nil {
		ok, wait, err = c.Shared.Allow(ctx, name, most, window)
		if err != nil {
			slog.Warn("can't count in Redis", "request_id", q.Context().Value(requestKey), "error", err)
			if strict {
				refuse(w, 503, "This isn't available right now. Try again in a moment.")
				return false
			}
		}
	}
	if c.Shared == nil || err != nil {
		ok, wait, _ = c.Memory.Allow(ctx, name, most, window)
	}
	if ok {
		return true
	}
	seconds := max(1, int(math.Ceil(wait.Seconds())))
	w.Header().Set("Retry-After", strconv.Itoa(seconds))
	after := strconv.Itoa(seconds) + " seconds"
	if seconds > 90 {
		after = strconv.Itoa((seconds+59)/60) + " minutes"
	}
	refuse(w, 429, "That's too many for now. Try again in "+after+".")
	return false
}

// Our services keep an unused connection open for 75 seconds. We stop using it after 30, so we never send a request at the
// moment they hang up. Go keeps only 2 spare connections by default, which would mean a new one for most requests.
var line = &http.Transport{MaxIdleConnsPerHost: 64, IdleConnTimeout: 30 * time.Second,
	DialContext: (&net.Dialer{Timeout: 2 * time.Second}).DialContext}

// proxy passes a request to one of our own services. "/api/routes" becomes "/routes".
func proxy(to *url.URL) *httputil.ReverseProxy {
	return &httputil.ReverseProxy{
		Transport: line,
		Rewrite: func(p *httputil.ProxyRequest) {
			p.Out.URL.Scheme, p.Out.URL.Host, p.Out.Host = to.Scheme, to.Host, to.Host
			p.Out.URL.Path, p.Out.URL.RawPath = strings.TrimPrefix(p.In.URL.Path, "/api"), ""
			// Start with a clean set of headers. So nobody can say "X-User-ID: someone else" from outside, and the
			// token goes no further than this.
			p.Out.Header = http.Header{"X-Request-Id": {p.In.Context().Value(requestKey).(string)}, "Accept": {"application/json"}}
			otel.GetTextMapPropagator().Inject(p.In.Context(), propagation.HeaderCarrier(p.Out.Header))
			if p.In.Context().Value(repeatKey) != nil {
				// Go sends a request again by itself if a service hung up before answering, but only if we say it is safe.
				// The empty list means "yes, but don't really send this header".
				p.Out.Header["X-Idempotency-Key"] = []string{}
			}
			if kind := p.In.Header.Get("Content-Type"); kind != "" {
				p.Out.Header.Set("Content-Type", kind)
			}
			if id, ok := p.In.Context().Value(userKey).(string); ok {
				p.Out.Header.Set("X-User-ID", id)
			}
			if email, ok := p.In.Context().Value(emailKey).(string); ok {
				p.Out.Header.Set("X-User-Email", email)
			}
		},
		ModifyResponse: func(r *http.Response) error {
			r.Header.Del("Server")
			return nil
		},
		ErrorHandler: unreadable,
	}
}

// tables passes /database on to the program that shows our tables. That program asks for the admin's name and password, so they
// go through here unchanged.
func tables(to *url.URL) http.Handler {
	next := &httputil.ReverseProxy{Transport: line, Rewrite: func(p *httputil.ProxyRequest) { p.SetURL(to) }, ErrorHandler: unreadable}
	return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		w.Header().Set("Cache-Control", "no-store") // rows can be personal
		next.ServeHTTP(w, q)
	})
}

// unreadable answers when the request couldn't be read, or the service behind us didn't answer.
func unreadable(w http.ResponseWriter, q *http.Request, err error) {
	var tooBig *http.MaxBytesError
	if errors.As(err, &tooBig) {
		refuse(w, 413, "That request is too big.")
		return
	}
	slog.Warn("no answer", "request_id", q.Context().Value(requestKey), "error", err)
	refuse(w, 503, "This part of SaafRoute isn't available right now. Try again in a moment.")
}

func (c *Config) config(w http.ResponseWriter, _ *http.Request) {
	var signIn any
	if c.Tokens != nil {
		signIn = map[string]string{"issuer": c.Issuer, "client": c.Client}
	}
	write(w, 200, map[string]any{"sign_in": signIn, "test_inbox": c.TestInbox})
}

func (c *Config) ready(w http.ResponseWriter, q *http.Request) {
	ctx, cancel := context.WithTimeout(q.Context(), 3*time.Second)
	defer cancel()
	ask, _ := http.NewRequestWithContext(ctx, http.MethodGet, c.Recommendation.JoinPath("ready").String(), nil)
	reply, err := http.DefaultClient.Do(ask)
	if err != nil {
		refuse(w, 503, "not ready")
		return
	}
	reply.Body.Close()
	if reply.StatusCode != 200 {
		refuse(w, 503, "not ready")
		return
	}
	write(w, 200, map[string]bool{"ready": true})
}

// outer gives every request a number, safety headers and one line in the log.
func (c *Config) outer(next http.Handler) http.Handler {
	signIn := ""
	if u, err := url.Parse(c.Issuer); err == nil && u.Host != "" {
		signIn = " " + u.Scheme + "://" + u.Host
	}
	policy := "default-src 'self'; connect-src 'self' https://tiles.openfreemap.org" + signIn +
		"; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
	return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		began, id := time.Now(), newID()
		forAPI := strings.HasPrefix(q.URL.Path, "/api/")
		quiet := !forAPI || q.URL.Path == "/api/ready" || q.URL.Path == "/api/alive"
		ctx, seenBy := q.Context(), trace.SpanFromContext(q.Context())
		if !quiet {
			ctx, seenBy = step(ctx, q.Method, trace.SpanKindServer)
			defer seenBy.End()
			if t := seenBy.SpanContext().TraceID(); t.IsValid() {
				id = t.String() // one number for both: paste a request's number into Grafana to see its picture
			}
		}
		h := w.Header()
		h.Set("X-Request-ID", id)
		h.Set("X-Content-Type-Options", "nosniff")
		h.Set("Referrer-Policy", "same-origin")
		h.Set("Content-Security-Policy", policy)
		if forAPI {
			h.Set("Cache-Control", "no-store") // answers can be personal
		}
		seen := &status{ResponseWriter: w, code: 200}
		q = q.WithContext(context.WithValue(ctx, requestKey, id))
		next.ServeHTTP(seen, q)
		if quiet {
			return
		}
		took := time.Since(began)
		seenBy.SetName(q.Pattern) // the path only. The rest can hold places
		facts := []attribute.KeyValue{attribute.String("http.route", q.Pattern), attribute.Int("http.response.status_code", seen.code)}
		seenBy.SetAttributes(facts...)
		if seen.code >= 500 {
			seenBy.SetStatus(codes.Error, "")
		}
		times.Record(ctx, took.Seconds(), metric.WithAttributes(facts...))
		slog.Info("request", "request_id", id, "call", q.Pattern, "status", seen.code, "ms", took.Milliseconds())
	})
}

type status struct {
	http.ResponseWriter
	code int
}

func (s *status) WriteHeader(code int) { s.code = code; s.ResponseWriter.WriteHeader(code) }

// Unwrap lets Go's proxy reach the real writer, for example to flush.
func (s *status) Unwrap() http.ResponseWriter { return s.ResponseWriter }

func page(folder string) http.Handler {
	files := http.FileServer(http.Dir(folder))
	return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		if strings.HasPrefix(q.URL.Path, "/assets/") {
			w.Header().Set("Cache-Control", "public, max-age=31536000, immutable") // their names change when they do
		} else {
			w.Header().Set("Cache-Control", "no-cache")
		}
		files.ServeHTTP(w, q)
	})
}

// address is the visitor's own address. On a laptop everyone is the same visitor, also in Kubernetes. Behind another proxy, on
// a public server, this must come from a header that only that proxy can set (CP-29).
func address(q *http.Request) string {
	host, _, err := net.SplitHostPort(q.RemoteAddr)
	if err != nil {
		return q.RemoteAddr
	}
	return host
}

func newID() string {
	b := make([]byte, 16)
	rand.Read(b)
	return hex.EncodeToString(b)
}

func refuse(w http.ResponseWriter, code int, text string) {
	write(w, code, map[string]string{"detail": text})
}

func write(w http.ResponseWriter, code int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(body)
}
