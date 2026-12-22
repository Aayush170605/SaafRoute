// Package limit counts requests, so one person can't use up the service.
package limit

import (
	"context"
	"errors"
	"sync"
	"sync/atomic"
	"time"

	"github.com/redis/go-redis/v9"
)

// Limiter says whether one more is allowed, and if not, how long to wait.
// The time starts at the first request and lasts `window`. Then the count starts again from zero.
type Limiter interface {
	Allow(ctx context.Context, key string, most int, window time.Duration) (ok bool, wait time.Duration, err error)
}

// Redis counts in one shared place, so the limit holds however many gateways run.
type Redis struct {
	Client *redis.Client
	rest   atomic.Int64 // don't ask before this time. After a failure we wait a little, or every request would be slow
}

const restFor = 5 * time.Second

var errResting = errors.New("redis failed a moment ago")

// Both steps happen as one. If we stopped between them, a count with no end date could block someone for ever.
var count = redis.NewScript(`
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end
return {n, redis.call('PTTL', KEYS[1])}`)

func (r *Redis) Allow(ctx context.Context, key string, most int, window time.Duration) (bool, time.Duration, error) {
	if time.Now().UnixNano() < r.rest.Load() {
		return false, 0, errResting
	}
	ctx, cancel := context.WithTimeout(ctx, 500*time.Millisecond)
	defer cancel()
	got, err := count.Run(ctx, r.Client, []string{"saafroute:limit:" + key}, window.Milliseconds()).Int64Slice()
	if err != nil {
		if !errors.Is(ctx.Err(), context.Canceled) { // a visitor who left says nothing about Redis
			r.rest.Store(time.Now().Add(restFor).UnixNano())
		}
		return false, 0, err
	}
	return got[0] <= int64(most), time.Duration(got[1]) * time.Millisecond, nil
}

// Memory counts inside this program. It is used without Docker, and for a while if Redis stops.
type Memory struct {
	Now  func() time.Time
	lock sync.Mutex
	all  map[string]*entry
}

type entry struct {
	n    int
	ends time.Time
}

const tooMany = 10_000

func (m *Memory) Allow(_ context.Context, key string, most int, window time.Duration) (bool, time.Duration, error) {
	m.lock.Lock()
	defer m.lock.Unlock()
	now := m.Now()
	if m.all == nil {
		m.all = map[string]*entry{}
	}
	if len(m.all) >= tooMany { // forget the ones that have ended
		for k, e := range m.all {
			if !now.Before(e.ends) {
				delete(m.all, k)
			}
		}
	}
	e := m.all[key]
	if e == nil || !now.Before(e.ends) {
		e = &entry{ends: now.Add(window)}
		m.all[key] = e
	}
	e.n++
	return e.n <= most, e.ends.Sub(now), nil
}
