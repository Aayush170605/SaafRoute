package auth

import (
	"context"
	"crypto/rsa"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net/http"
	"sync"
	"time"
)

var (
	ErrKeysUnavailable = errors.New("the sign-in service can't be reached")
	ErrUnknownKey      = errors.New("signed with a key we don't know")
)

const (
	refreshAfter = time.Hour        // look for changed keys now and then
	askAgain     = 10 * time.Second // so made-up key names can't make us flood Keycloak with questions
)

// Keys remembers Keycloak's public keys. We check signatures ourselves, so a request never waits for Keycloak,
// and people stay signed in while Keycloak restarts.
type Keys struct {
	URL    string
	Client *http.Client
	Now    func() time.Time

	lock   sync.Mutex
	known  map[string]*rsa.PublicKey
	loaded time.Time // last success
	asked  time.Time // last try
	broken bool      // the last try failed
}

func NewKeys(url string) *Keys {
	return &Keys{URL: url, Client: &http.Client{Timeout: 3 * time.Second}, Now: time.Now}
}

func (k *Keys) Get(ctx context.Context, id string) (*rsa.PublicKey, error) {
	k.lock.Lock()
	defer k.lock.Unlock()
	now := k.Now()
	key := k.known[id]
	if key != nil && now.Sub(k.loaded) < refreshAfter {
		return key, nil
	}
	if now.Sub(k.asked) >= askAgain {
		// This takes the place of a user's request, but the result is for everyone. So it goes on if that user leaves.
		found, err := k.download(context.WithoutCancel(ctx))
		k.asked, k.broken = now, err != nil
		if err == nil {
			k.known, k.loaded = found, now // replace, so a key that Keycloak removed stops working
			key = found[id]
		}
	}
	switch {
	case key != nil: // maybe an old one, if Keycloak is down right now
		return key, nil
	case k.broken:
		return nil, ErrKeysUnavailable
	default:
		return nil, ErrUnknownKey
	}
}

func (k *Keys) download(ctx context.Context) (map[string]*rsa.PublicKey, error) {
	ask, err := http.NewRequestWithContext(ctx, http.MethodGet, k.URL, nil)
	if err != nil {
		return nil, err
	}
	reply, err := k.Client.Do(ask)
	if err != nil {
		return nil, err
	}
	defer reply.Body.Close()
	if reply.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("keys: status %d", reply.StatusCode)
	}
	var list struct {
		Keys []struct{ Kid, Kty, Use, Alg, N, E string }
	}
	if err := json.NewDecoder(io.LimitReader(reply.Body, 1<<20)).Decode(&list); err != nil {
		return nil, err
	}
	found := map[string]*rsa.PublicKey{}
	for _, j := range list.Keys {
		if j.Kty != "RSA" || j.Use != "sig" || j.Alg != "RS256" { // Keycloak also lists a key for encryption
			continue
		}
		n, err1 := base64.RawURLEncoding.DecodeString(j.N)
		e, err2 := base64.RawURLEncoding.DecodeString(j.E)
		if err1 != nil || err2 != nil || len(n) < 256 || len(e) == 0 || len(e) > 4 { // 256 bytes is 2048 bits
			continue
		}
		found[j.Kid] = &rsa.PublicKey{N: new(big.Int).SetBytes(n), E: int(new(big.Int).SetBytes(e).Int64())}
	}
	if len(found) == 0 {
		return nil, errors.New("keys: none that we can use")
	}
	return found, nil
}
