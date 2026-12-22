// Package auth decides whether a sign-in token is real and who it belongs to.
package auth

import (
	"context"
	"errors"
	"fmt"
	"slices"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

// User is what we take from a token. ID is Keycloak's own number for the person, which never changes.
type User struct {
	ID            string
	Email         string
	EmailVerified bool
	Roles         []string
}

func (u *User) Has(role string) bool { return slices.Contains(u.Roles, role) }

type claims struct {
	jwt.RegisteredClaims
	Type          string `json:"typ"`
	Email         string `json:"email"`
	EmailVerified bool   `json:"email_verified"`
	Realm         struct {
		Roles []string `json:"roles"`
	} `json:"realm_access"`
}

type Checker struct {
	parser *jwt.Parser
	keys   *Keys
}

// NewChecker accepts only tokens that this issuer made for this audience.
func NewChecker(issuer, audience string, keys *Keys) *Checker {
	return &Checker{keys: keys, parser: jwt.NewParser(
		// Only this method. Otherwise a token could say "no signature", or use our public key as a password.
		jwt.WithValidMethods([]string{"RS256"}),
		jwt.WithIssuer(issuer),         // made by our Keycloak, not by someone else's
		jwt.WithAudience(audience),     // made for our API, not for another app that uses the same Keycloak
		jwt.WithExpirationRequired(),   // a token with no end date is refused
		jwt.WithIssuedAt(),             // not from the future
		jwt.WithLeeway(10*time.Second), // two computers' clocks are never exactly equal
	)}
}

// Check returns ErrKeysUnavailable if we can't tell, and any other error if the token is bad.
func (c *Checker) Check(ctx context.Context, token string) (*User, error) {
	var got claims
	_, err := c.parser.ParseWithClaims(token, &got, func(t *jwt.Token) (any, error) {
		id, _ := t.Header["kid"].(string)
		return c.keys.Get(ctx, id)
	})
	if errors.Is(err, ErrKeysUnavailable) {
		return nil, ErrKeysUnavailable
	}
	if err != nil {
		return nil, fmt.Errorf("token refused: %w", err)
	}
	if got.Type != "Bearer" { // Keycloak also signs ID and refresh tokens. Those aren't for calling an API
		return nil, errors.New("token refused: not an access token")
	}
	if got.Subject == "" {
		return nil, errors.New("token refused: no user")
	}
	return &User{ID: got.Subject, Email: got.Email, EmailVerified: got.EmailVerified, Roles: got.Realm.Roles}, nil
}
