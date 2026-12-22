// Package api is the only door to SaafRoute. It checks who is asking, counts requests and passes them on.
package api

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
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

	"github.com/Aayush170605/SaafRoute/services/gateway/auth"
	"github.com/Aayush170605/SaafRoute/services/gateway/limit"
)

type access int

const (
	anyone   access = iota // signed in or not. But a bad token is always refused
	member                 // has the role "user"
	reviewer               // has the role "reviewer"
)

const (
	perMinute  = 60 // for each person (start value)
	biggest    = 16 << 10
	giveUp     = 10 * time.Second
	needsEmail = true
)

// rule is one line of the public API.
type rule struct {
	call  string
	who   access
	to    *url.URL
	most  int // allowed each hour, on top of the limit per minute. 0: no extra limit
	email bool
}

type Config struct {
	Recommendation, Environment *url.URL
	Tokens                      *auth.Checker // nil: signing in is switched off
	Shared                      limit.Limiter // Redis. nil: count in memory
	Memory                      *limit.Memory
	Issuer, Client              string // told to the web page, so it knows where to sign in
	Web                         string // folder with the finished page. Empty: don't serve it
	// TestInbox is set only when no email can reach a real person: a test program catches them all, and this is its
	// address. Then an unconfirmed address is safe to "send" to. Empty: email is real, so addresses must be confirmed.
	TestInbox string
}

func (c *Config) rules() []rule {
	r, e := c.Recommendation, c.Environment
	return []rule{
		{call: "POST /api/routes", who: anyone, to: r},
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
		{call: "POST /api/assistant", who: member, to: nil}, // Phase 5
	}
}

// Handler builds the whole gateway.
func (c *Config) Handler() http.Handler {
	mux := http.NewServeMux()
	proxies := map[*url.URL]*httputil.ReverseProxy{c.Recommendation: proxy(c.Recommendation), c.Environment: proxy(c.Environment)}
	for _, r := range c.rules() {
		mux.Handle(r.call, c.guard(r, proxies[r.to]))
	}
	mux.HandleFunc("GET /api/config", c.config)
	mux.HandleFunc("GET /api/ready", c.ready)
	mux.HandleFunc("/api/", func(w http.ResponseWriter, _ *http.Request) { refuse(w, 404, "There is nothing here.") })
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
)

var realID = regexp.MustCompile(`^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$`)

// guard does the four checks, in this order: token, limit, role, then what this call needs.
func (c *Config) guard(r rule, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		user, problem := c.user(q)
		who := "guest:" + address(q)
		if user != nil {
			who = "user:" + user.ID
		}
		if ok := c.allow(w, q, "minute:"+who, perMinute, time.Minute, false); !ok {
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
		if r.to == nil {
			refuse(w, 501, "The trip assistant isn't built yet.")
			return
		}
		if user != nil {
			ctx = context.WithValue(ctx, userKey, user.ID)
		}
		ctx, cancel := context.WithTimeout(ctx, giveUp)
		defer cancel()
		q = q.WithContext(ctx)
		q.Body = http.MaxBytesReader(w, q.Body, biggest)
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
	ok, wait, err := false, time.Duration(0), error(nil)
	if c.Shared != nil {
		ok, wait, err = c.Shared.Allow(q.Context(), name, most, window)
		if err != nil {
			slog.Warn("can't count in Redis", "request_id", q.Context().Value(requestKey), "error", err)
			if strict {
				refuse(w, 503, "This isn't available right now. Try again in a moment.")
				return false
			}
		}
	}
	if c.Shared == nil || err != nil {
		ok, wait, _ = c.Memory.Allow(q.Context(), name, most, window)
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

// proxy passes a request to one of our own services. "/api/routes" becomes "/routes".
func proxy(to *url.URL) *httputil.ReverseProxy {
	return &httputil.ReverseProxy{
		Rewrite: func(p *httputil.ProxyRequest) {
			p.Out.URL.Scheme, p.Out.URL.Host, p.Out.Host = to.Scheme, to.Host, to.Host
			p.Out.URL.Path, p.Out.URL.RawPath = strings.TrimPrefix(p.In.URL.Path, "/api"), ""
			// Start with a clean set of headers. So nobody can say "X-User-ID: someone else" from outside, and the
			// token goes no further than this.
			p.Out.Header = http.Header{"X-Request-Id": {p.In.Context().Value(requestKey).(string)}, "Accept": {"application/json"}}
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
		ErrorHandler: func(w http.ResponseWriter, q *http.Request, err error) {
			var tooBig *http.MaxBytesError
			if errors.As(err, &tooBig) {
				refuse(w, 413, "That request is too big.")
				return
			}
			slog.Warn("a service didn't answer", "request_id", q.Context().Value(requestKey), "error", err)
			refuse(w, 503, "This part of SaafRoute isn't available right now. Try again in a moment.")
		},
	}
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
		h := w.Header()
		h.Set("X-Request-ID", id)
		h.Set("X-Content-Type-Options", "nosniff")
		h.Set("Referrer-Policy", "same-origin")
		h.Set("Content-Security-Policy", policy)
		forAPI := strings.HasPrefix(q.URL.Path, "/api/")
		if forAPI {
			h.Set("Cache-Control", "no-store") // answers can be personal
		}
		seen := &status{ResponseWriter: w, code: 200}
		q = q.WithContext(context.WithValue(q.Context(), requestKey, id))
		next.ServeHTTP(seen, q)
		if forAPI && q.URL.Path != "/api/ready" { // the path only. The rest can hold places
			slog.Info("request", "request_id", id, "call", q.Pattern, "status", seen.code, "ms", time.Since(began).Milliseconds())
		}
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

// address is the visitor's own address. Behind another proxy this must come from a header that we trust (Phase 4).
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
