// The gateway: the only part of SaafRoute that a browser talks to.
package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"syscall"
	"time"

	"github.com/redis/go-redis/v9"

	"github.com/Aayush170605/SaafRoute/services/gateway/api"
	"github.com/Aayush170605/SaafRoute/services/gateway/auth"
	"github.com/Aayush170605/SaafRoute/services/gateway/limit"
	"github.com/Aayush170605/SaafRoute/services/shared/telemetry"
)

func setting(name, otherwise string) string {
	if v := os.Getenv(name); v != "" {
		return v
	}
	return otherwise
}

func main() {
	if err := run(); err != nil {
		slog.Error("gateway stopped", "error", err)
		os.Exit(1)
	}
}

func run() error {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	finish := telemetry.Start(ctx, "gateway")
	defer finish()

	recommendation, err1 := url.Parse(setting("RECOMMENDATION_URL", "http://127.0.0.1:8001"))
	environment, err2 := url.Parse(setting("ENVIRONMENT_URL", "http://127.0.0.1:8002"))
	agents, err3 := url.Parse(setting("AGENTS_URL", "http://127.0.0.1:8004"))
	if err := errors.Join(err1, err2, err3); err != nil {
		return err
	}
	config := &api.Config{Recommendation: recommendation, Environment: environment, Agents: agents, Memory: &limit.Memory{Now: time.Now},
		Issuer: strings.TrimRight(os.Getenv("OIDC_ISSUER"), "/"), Client: setting("OIDC_CLIENT", "web"), Web: os.Getenv("WEB_DIR"),
		TestInbox: os.Getenv("TEST_INBOX"), PerMinute: api.PerMinute}
	if most, err := strconv.Atoi(os.Getenv("PER_MINUTE")); err == nil && most > 0 {
		config.PerMinute = most
	}
	if address := os.Getenv("DATABASE_PAGE"); address != "" {
		page, err := url.Parse(address)
		if err != nil {
			return fmt.Errorf("DATABASE_PAGE: %w", err)
		}
		config.DatabasePage = page
	}
	if config.Issuer != "" {
		keys := auth.NewKeys(setting("OIDC_KEYS_URL", config.Issuer+"/protocol/openid-connect/certs"))
		config.Tokens = auth.NewChecker(config.Issuer, setting("OIDC_AUDIENCE", "saafroute-api"), keys)
	}
	if address := os.Getenv("REDIS_URL"); address != "" {
		options, err := redis.ParseURL(address)
		if err != nil {
			return fmt.Errorf("REDIS_URL: %w", err)
		}
		client := redis.NewClient(options)
		defer client.Close()
		config.Shared = &limit.Redis{Client: client}
	}

	server := &http.Server{Addr: setting("GATEWAY_ADDR", "127.0.0.1:8000"), Handler: config.Handler(),
		ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second, WriteTimeout: 30 * time.Second, IdleTimeout: 2 * time.Minute}
	failed := make(chan error, 1)
	go func() { failed <- server.ListenAndServe() }()
	slog.Info("gateway is ready", "address", server.Addr, "sign_in", config.Tokens != nil, "shared_limits", config.Shared != nil)
	select {
	case err := <-failed:
		return err
	case <-ctx.Done():
		ending, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		return server.Shutdown(ending) // finish the requests we have
	}
}
