package main

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/alicebob/miniredis/v2"
	"github.com/redis/go-redis/v9"

	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/testmap"
)

func TestCostsComeFromRedisThenFromTheFile(t *testing.T) {
	g, ctx := testmap.Load(t), context.Background()
	cache := miniredis.RunT(t)
	file := filepath.Join(t.TempDir(), "costs.bin")
	from := source{redis: redis.NewClient(&redis.Options{Addr: cache.Addr(), MaxRetries: -1}), file: file}
	store := &costs.Store{}
	expect := func(what string, version int64) {
		t.Helper()
		if now := store.Current(); now == nil || now.Version != version {
			t.Fatalf("%s: got %v, want version %d", what, now, version)
		}
	}
	put := func(version string, data []byte) {
		cache.Set(redisKey, string(data))
		cache.Set(redisKey+":version", version)
	}

	if from.refresh(ctx, g, store) == nil {
		t.Fatal("no costs anywhere, but no error")
	}
	put("5", testmap.Costs(t, g, 5))
	if err := from.refresh(ctx, g, store); err != nil {
		t.Fatal(err)
	}
	expect("from Redis", 5)

	put("6", []byte("rubbish"))
	if from.refresh(ctx, g, store) == nil {
		t.Fatal("rubbish was accepted")
	}
	expect("rubbish in Redis", 5)

	cache.Close()
	if from.refresh(ctx, g, store) == nil {
		t.Fatal("Redis is down and there is no file, but no error")
	}
	expect("Redis down", 5)
	if err := os.WriteFile(file, testmap.Costs(t, g, 8), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := from.refresh(ctx, g, store); err != nil {
		t.Fatal(err)
	}
	expect("Redis down, new file", 8)
}
