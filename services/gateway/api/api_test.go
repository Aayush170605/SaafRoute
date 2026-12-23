package api

import (
	"bytes"
	"context"
	"crypto"
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"io"
	"log/slog"
	"math/big"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/alicebob/miniredis/v2"
	"github.com/golang-jwt/jwt/v5"
	"github.com/redis/go-redis/v9"

	"github.com/Aayush170605/SaafRoute/services/gateway/auth"
	"github.com/Aayush170605/SaafRoute/services/gateway/limit"
)

const issuer = "http://sign-in.test/realms/saafroute"

var ours, other = newKey(), newKey()

func newKey() *rsa.PrivateKey {
	k, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		panic(err)
	}
	return k
}

// world is a gateway with a pretend Keycloak and pretend services that write down what they receive.
type world struct {
	*httptest.Server
	config   *Config
	got      []*http.Request // what reached our services
	bodies   []string
	keycloak *httptest.Server
	redis    *miniredis.Miniredis
}

func start(t *testing.T) *world {
	t.Helper()
	w := &world{redis: miniredis.RunT(t)}
	service := func(name string) *url.URL {
		s := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, q *http.Request) {
			body, err := io.ReadAll(q.Body)
			if err != nil {
				return
			}
			w.got, w.bodies = append(w.got, q), append(w.bodies, string(body))
			_, _ = rw.Write([]byte(`{"from":"` + name + `"}`))
		}))
		t.Cleanup(s.Close)
		u, _ := url.Parse(s.URL)
		return u
	}
	w.keycloak = httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, _ *http.Request) {
		n := base64.RawURLEncoding.EncodeToString(ours.N.Bytes())
		e := base64.RawURLEncoding.EncodeToString(big.NewInt(int64(ours.E)).Bytes())
		_ = json.NewEncoder(rw).Encode(map[string]any{"keys": []map[string]string{
			{"kid": "for-encryption", "kty": "RSA", "use": "enc", "alg": "RSA-OAEP", "n": n, "e": e},
			{"kid": "ours", "kty": "RSA", "use": "sig", "alg": "RS256", "n": n, "e": e}}})
	}))
	t.Cleanup(w.keycloak.Close)
	w.config = &Config{Recommendation: service("recommendation"), Environment: service("environment"), Agents: service("agents"),
		Tokens: auth.NewChecker(issuer, "saafroute-api", auth.NewKeys(w.keycloak.URL)), Issuer: issuer, Client: "web", PerMinute: PerMinute,
		Memory: &limit.Memory{Now: time.Now}, Shared: &limit.Redis{Client: redis.NewClient(&redis.Options{Addr: w.redis.Addr(), MaxRetries: -1})}}
	w.Server = httptest.NewServer(w.config.Handler())
	t.Cleanup(w.Close)
	return w
}

func good(id string, roles ...string) jwt.MapClaims {
	now := time.Now()
	return jwt.MapClaims{"iss": issuer, "aud": []string{"saafroute-api", "account"}, "sub": id, "typ": "Bearer", "iat": now.Unix(),
		"exp": now.Add(5 * time.Minute).Unix(), "email": id + "@example.com", "email_verified": true,
		"realm_access": map[string]any{"roles": roles}}
}

func sign(c jwt.MapClaims, key crypto.PrivateKey, method jwt.SigningMethod, kid string) string {
	t := jwt.NewWithClaims(method, c)
	t.Header["kid"] = kid
	s, err := t.SignedString(key)
	if err != nil {
		panic(err)
	}
	return s
}

func token(c jwt.MapClaims) string { return sign(c, ours, jwt.SigningMethodRS256, "ours") }

func (w *world) ask(t *testing.T, method, path, token string, more ...string) (int, string, http.Header) {
	t.Helper()
	q, _ := http.NewRequest(method, w.URL+path, strings.NewReader(`{"a":1}`))
	q.Header.Set("Content-Type", "application/json")
	if token != "" {
		q.Header.Set("Authorization", "Bearer "+token)
	}
	for i := 0; i < len(more); i += 2 {
		q.Header.Set(more[i], more[i+1])
	}
	r, err := http.DefaultClient.Do(q)
	if err != nil {
		t.Fatal(err)
	}
	defer r.Body.Close()
	body, _ := io.ReadAll(r.Body)
	return r.StatusCode, string(body), r.Header
}

const report = "/api/incidents/0b8f3c1e-1111-4222-8333-123456789abc"

// Every call in the public API, with no token, a wrong token, a user and a reviewer.
func TestEveryCallWithEveryKindOfVisitor(t *testing.T) {
	calls := []struct {
		method, path, service string
		guest, user, reviewer int
	}{
		{"POST", "/api/routes", "recommendation", 200, 200, 200},
		{"GET", "/api/me/preferences", "recommendation", 401, 200, 200},
		{"PUT", "/api/me/preferences", "recommendation", 401, 200, 200},
		{"POST", "/api/me/send-route", "recommendation", 401, 200, 200},
		{"GET", "/api/places?q=heb", "environment", 200, 200, 200},
		{"GET", "/api/best-time", "environment", 200, 200, 200},
		{"GET", "/api/incidents", "environment", 200, 200, 200},
		{"POST", "/api/reports", "environment", 401, 200, 200},
		{"GET", "/api/incidents/waiting", "environment", 401, 403, 200},
		{"POST", report + "/approve", "environment", 401, 403, 200},
		{"POST", report + "/reject", "environment", 401, 403, 200},
		{"POST", report + "/end", "environment", 401, 403, 200},
		{"POST", "/api/assistant", "agents", 401, 200, 200},
		{"POST", "/api/notices", "agents", 401, 403, 200},
		{"GET", "/api/notices", "agents", 401, 403, 200},
	}
	w := start(t)
	if len(calls) != len(w.config.rules()) {
		t.Fatalf("this test knows %d calls, but the gateway has %d", len(calls), len(w.config.rules()))
	}
	expired := good("ravi", "user")
	expired["exp"] = time.Now().Add(-time.Minute).Unix()
	for _, c := range calls {
		for _, visitor := range []struct {
			name, token string
			want        int
		}{
			{"guest", "", c.guest}, {"wrong token", "abc.def.ghi", 401}, {"expired token", token(expired), 401},
			{"user", token(good("ravi", "user")), c.user}, {"reviewer", token(good("meera", "user", "reviewer")), c.reviewer},
			{"account with no role", token(good("nobody")), map[bool]int{true: 200, false: 403}[c.guest == 200]},
		} {
			w.got = nil
			w.redis.FlushAll()
			code, body, head := w.ask(t, c.method, c.path, visitor.token)
			if code != visitor.want {
				t.Errorf("%s %s as %s: got %d, want %d (%s)", c.method, c.path, visitor.name, code, visitor.want, body)
			}
			if (code == 200) != (len(w.got) == 1) || (code == 200 && !strings.Contains(body, c.service)) {
				t.Errorf("%s %s as %s: reached %d services: %s", c.method, c.path, visitor.name, len(w.got), body)
			}
			if len(head.Get("X-Request-ID")) != 32 || head.Get("Cache-Control") != "no-store" {
				t.Errorf("%s %s: headers %v", c.method, c.path, head)
			}
		}
	}
}

func TestForgedTokensAreRefused(t *testing.T) {
	with := func(name string, value any) jwt.MapClaims {
		c := good("ravi", "user")
		if value == nil {
			delete(c, name)
		} else {
			c[name] = value
		}
		return c
	}
	public, _ := x509.MarshalPKIXPublicKey(&ours.PublicKey)
	real := token(good("ravi", "user"))
	parts := strings.Split(real, ".")
	changed, _ := json.Marshal(good("ravi", "user", "reviewer"))
	cases := map[string]string{
		"signed by someone else":            sign(good("ravi", "user"), other, jwt.SigningMethodRS256, "ours"),
		"signed with a key we don't know":   sign(good("ravi", "user"), other, jwt.SigningMethodRS256, "new"),
		"no signature":                      sign(good("ravi", "user"), jwt.UnsafeAllowNoneSignatureType, jwt.SigningMethodNone, "ours"),
		"our public key used as a password": sign(good("ravi", "user"), public, jwt.SigningMethodHS256, "ours"),
		"the encryption key":                sign(good("ravi", "user"), ours, jwt.SigningMethodRS256, "for-encryption"),
		"another method with the right key": sign(good("ravi", "user"), ours, jwt.SigningMethodRS512, "ours"),
		"a role added after signing":        parts[0] + "." + base64.RawURLEncoding.EncodeToString(changed) + "." + parts[2],
		"from another issuer":               token(with("iss", "http://bad.test/realms/saafroute")),
		"for another app":                   token(with("aud", "account")),
		"for nobody":                        token(with("aud", nil)),
		"never ends":                        token(with("exp", nil)),
		"ended a minute ago":                token(with("exp", time.Now().Add(-time.Minute).Unix())),
		"made in the future":                token(with("iat", time.Now().Add(time.Hour).Unix())),
		"an ID token":                       token(with("typ", "ID")),
		"a refresh token":                   token(with("typ", "Refresh")),
		"no user":                           token(with("sub", nil)),
	}
	w := start(t)
	for name, forged := range cases {
		w.redis.FlushAll()
		// Even on a call that guests may use: a bad token is refused, not treated as "no token".
		if code, _, _ := w.ask(t, "POST", "/api/routes", forged); code != 401 {
			t.Errorf("%s: got %d, want 401", name, code)
		}
	}
	if len(w.got) != 0 {
		t.Errorf("%d forged requests reached a service", len(w.got))
	}
	if code, _, _ := w.ask(t, "POST", "/api/routes", real); code != 200 {
		t.Errorf("the real token: got %d", code)
	}
}

func TestOurServicesHearTheTruthAboutWhoIsAsking(t *testing.T) {
	w := start(t)
	lies := []string{"X-User-ID", "asha", "X-User-Email", "someone@else.com", "X-Request-ID", "mine", "Cookie", "a=b"}
	w.ask(t, "POST", "/api/routes", token(good("ravi", "user")), lies...)
	w.ask(t, "POST", "/api/routes", "", lies...)
	w.ask(t, "POST", "/api/me/send-route", token(good("ravi", "user")), lies...)
	w.ask(t, "GET", "/api/places?q=mg%20road", "")
	for i, want := range []struct{ user, email string }{{"ravi", ""}, {"", ""}, {"ravi", "ravi@example.com"}, {"", ""}} {
		h := w.got[i].Header
		if h.Get("X-User-ID") != want.user || h.Get("X-User-Email") != want.email {
			t.Errorf("request %d: user %q, email %q", i, h.Get("X-User-ID"), h.Get("X-User-Email"))
		}
		if h.Get("Authorization") != "" || h.Get("Cookie") != "" || len(h.Get("X-Request-ID")) != 32 {
			t.Errorf("request %d carried too much: %v", i, h)
		}
	}
	if w.got[0].URL.Path != "/routes" || w.bodies[0] != `{"a":1}` || w.got[3].URL.Query().Get("q") != "mg road" {
		t.Errorf("changed on the way: %s %s %s", w.got[0].URL, w.bodies[0], w.got[3].URL)
	}
}

func TestLimitPerPersonPerMinute(t *testing.T) {
	w := start(t)
	ravi, asha := token(good("ravi", "user")), token(good("asha", "user"))
	for i := range PerMinute {
		if code, body, _ := w.ask(t, "GET", "/api/places", ravi); code != 200 {
			t.Fatalf("request %d: %d %s", i+1, code, body)
		}
	}
	code, body, head := w.ask(t, "GET", "/api/places", ravi)
	if code != 429 || head.Get("Retry-After") == "" || !strings.Contains(body, "Try again in") {
		t.Errorf("request 61: %d %s", code, body)
	}
	if code, _, _ := w.ask(t, "GET", "/api/places", asha); code != 200 {
		t.Errorf("someone else was blocked too: %d", code)
	}
	w.redis.FastForward(time.Minute)
	if code, _, _ := w.ask(t, "GET", "/api/places", ravi); code != 200 {
		t.Errorf("a minute later: %d", code)
	}
}

func TestSixthEmailInAnHourIsRefused(t *testing.T) {
	w := start(t)
	ravi := token(good("ravi", "user"))
	for i := range 6 {
		want := 200
		if i == 5 {
			want = 429
		}
		if code, body, _ := w.ask(t, "POST", "/api/me/send-route", ravi); code != want {
			t.Errorf("email %d: got %d, want %d (%s)", i+1, code, want, body)
		}
	}
	w.redis.FastForward(time.Hour)
	if code, _, _ := w.ask(t, "POST", "/api/me/send-route", ravi); code != 200 {
		t.Errorf("an hour later: %d", code)
	}
}

func TestAnAddressMustBeConfirmedBeforeWeWriteToIt(t *testing.T) {
	w := start(t)
	c := good("ravi", "user")
	c["email_verified"] = false
	if code, _, _ := w.ask(t, "POST", "/api/me/send-route", token(c)); code != 403 || len(w.got) != 0 {
		t.Errorf("got %d", code)
	}
	w.config.TestInbox = "http://inbox.test" // now no email can reach a real person, so there is nothing to protect
	if code, _, _ := w.ask(t, "POST", "/api/me/send-route", token(c)); code != 200 {
		t.Errorf("with a test inbox: %d", code)
	}
	if _, body, _ := w.ask(t, "GET", "/api/config", ""); !strings.Contains(body, `"test_inbox":"http://inbox.test"`) {
		t.Error(body)
	}
}

func TestWhenRedisStopsPeopleCanStillPlanButNotSendEmail(t *testing.T) {
	w := start(t)
	w.redis.Close()
	ravi := token(good("ravi", "user"))
	if code, _, _ := w.ask(t, "POST", "/api/routes", ravi); code != 200 {
		t.Errorf("routes: %d", code)
	}
	if code, _, _ := w.ask(t, "POST", "/api/me/send-route", ravi); code != 503 {
		t.Errorf("email: %d", code)
	}
	for range PerMinute {
		w.ask(t, "GET", "/api/places", ravi)
	}
	if code, _, _ := w.ask(t, "GET", "/api/places", ravi); code != 429 {
		t.Errorf("the limit must still hold: %d", code)
	}
}

func TestWhenKeycloakStops(t *testing.T) {
	w := start(t)
	ravi := token(good("ravi", "user"))
	w.ask(t, "GET", "/api/places", ravi) // the gateway now knows the keys
	w.keycloak.Close()
	if code, _, _ := w.ask(t, "GET", "/api/me/preferences", ravi); code != 200 {
		t.Errorf("signed in before it stopped: %d", code)
	}
	fresh := start(t)
	fresh.keycloak.Close()
	if code, _, _ := fresh.ask(t, "GET", "/api/me/preferences", ravi); code != 503 {
		t.Errorf("we can't tell, so it isn't the user's fault: %d", code)
	}
	if code, _, _ := fresh.ask(t, "POST", "/api/routes", ""); code != 200 {
		t.Errorf("guests don't need Keycloak: %d", code)
	}
}

func TestSmallThings(t *testing.T) {
	w := start(t)
	w.config.Recommendation.Host = "127.0.0.1:1"
	if code, body, _ := w.ask(t, "POST", "/api/routes", ""); code != 503 || !strings.Contains(body, "Try again") {
		t.Errorf("a service is down: %d %s", code, body)
	}
	if code, _, _ := w.ask(t, "GET", "/api/places/near?lat=1&lon=1", ""); code != 404 {
		t.Errorf("an inside call is open to everyone: %d", code)
	}
	if code, _, _ := w.ask(t, "POST", "/api/incidents/..%2Fwaiting/approve", token(good("m", "user", "reviewer"))); code != 404 {
		t.Errorf("a strange id: %d", code)
	}
	r, err := http.Post(w.URL+"/api/reports", "application/json", bytes.NewReader(make([]byte, biggest+1)))
	if err != nil || r.StatusCode != 401 {
		t.Errorf("%v %v", r, err)
	}
	q, _ := http.NewRequest("POST", w.URL+"/api/reports", bytes.NewReader(make([]byte, biggest+1)))
	q.Header.Set("Authorization", "Bearer "+token(good("ravi", "user")))
	if r, err = http.DefaultClient.Do(q); err != nil || r.StatusCode != 413 {
		t.Errorf("too big: %v %v", r, err)
	}
}

func TestTheLogHoldsNoSecretsOrPlaces(t *testing.T) {
	var out bytes.Buffer
	before := slog.Default()
	slog.SetDefault(slog.New(slog.NewTextHandler(&out, nil)))
	defer slog.SetDefault(before)
	w := start(t)
	ravi := token(good("ravi", "user"))
	w.ask(t, "GET", "/api/places?q=myhome", ravi)
	w.ask(t, "POST", "/api/me/send-route", ravi)
	w.ask(t, "POST", "/api/routes", "bad.token.here")
	for _, secret := range []string{"myhome", "ravi", ravi, "bad.token"} {
		if strings.Contains(out.String(), secret) {
			t.Errorf("the log has %.20q:\n%s", secret, out.String())
		}
	}
	if !strings.Contains(out.String(), `call="GET /api/places"`) {
		t.Errorf("the log is missing the call:\n%s", out.String())
	}
}

func TestThePageAndSignInSettings(t *testing.T) {
	w := start(t)
	folder := t.TempDir()
	if err := os.WriteFile(filepath.Join(folder, "index.html"), []byte("<p>hello"), 0o600); err != nil {
		t.Fatal(err)
	}
	w.config.Web = folder
	w.Config.Handler = w.config.Handler()
	code, body, head := w.ask(t, "GET", "/", "")
	if code != 200 || body != "<p>hello" || !strings.Contains(head.Get("Content-Security-Policy"), "http://sign-in.test") {
		t.Errorf("%d %s %v", code, body, head)
	}
	if _, body, _ = w.ask(t, "GET", "/api/config", ""); !strings.Contains(body, `"client":"web"`) {
		t.Error(body)
	}
	w.config.Tokens = nil // no Docker, so no Keycloak
	if _, body, _ = w.ask(t, "GET", "/api/config", ""); !strings.Contains(body, `"sign_in":null`) {
		t.Error(body)
	}
	if code, _, _ = w.ask(t, "GET", "/api/me/preferences", ""); code != 401 {
		t.Errorf("%d", code)
	}
}

func TestMadeUpKeyNamesDontFloodKeycloak(t *testing.T) {
	asked := 0
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { asked++; w.WriteHeader(500) }))
	defer s.Close()
	keys := auth.NewKeys(s.URL)
	for range 50 {
		_, _ = keys.Get(context.Background(), "made-up")
	}
	if asked != 1 {
		t.Errorf("asked %d times", asked)
	}
}

// The program behind /database asks for a name and a password itself. The gateway must carry both ways unchanged.
func TestTheDatabasePageIsPassedOnOnlyWhereItIsSwitchedOn(t *testing.T) {
	w := start(t)
	if code, _, _ := w.ask(t, "GET", "/database/", ""); code != 404 {
		t.Fatalf("switched off, but answered %d", code)
	}
	var paths []string
	viewer := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, q *http.Request) {
		paths = append(paths, q.URL.RequestURI())
		if name, password, _ := q.BasicAuth(); name != "me@example.com" || password != "123" {
			rw.Header().Set("WWW-Authenticate", `Basic realm="tables"`)
			rw.WriteHeader(401)
		}
	}))
	defer viewer.Close()
	w.config.DatabasePage, _ = url.Parse(viewer.URL)
	gateway := httptest.NewServer(w.config.Handler())
	defer gateway.Close()

	reply, err := http.Get(gateway.URL + "/database") // without the last slash, as people type it
	if err != nil {
		t.Fatal(err)
	}
	reply.Body.Close()
	if reply.StatusCode != 401 || !strings.HasPrefix(reply.Header.Get("WWW-Authenticate"), "Basic") {
		t.Fatalf("without a password: %d %v", reply.StatusCode, reply.Header)
	}
	q, _ := http.NewRequest("GET", gateway.URL+"/database/api/tables/environment.roads/rows?limit=2", nil)
	q.SetBasicAuth("me@example.com", "123")
	if reply, err = http.DefaultClient.Do(q); err != nil {
		t.Fatal(err)
	}
	reply.Body.Close()
	if reply.StatusCode != 200 || reply.Header.Get("Cache-Control") != "no-store" {
		t.Fatalf("with the password: %d %v", reply.StatusCode, reply.Header)
	}
	if got := strings.Join(paths, " "); got != "/database/ /database/api/tables/environment.roads/rows?limit=2" {
		t.Fatalf("the program was asked for %s", got)
	}
}
