package pool

import (
	"errors"
	"sync"
	"sync/atomic"
	"testing"
)

// Many goroutines submit while another closes the pool. Every accepted job must run exactly once.
func TestCloseLosesNoAcceptedJob(t *testing.T) {
	for range 200 {
		p := New(4)
		var accepted, ran atomic.Int64
		var senders sync.WaitGroup
		for range 20 {
			senders.Go(func() {
				for range 20 {
					if p.Submit(func() { ran.Add(1) }) == nil {
						accepted.Add(1)
					}
				}
			})
		}
		p.Close()
		done := ran.Load()
		senders.Wait()
		if accepted.Load() != ran.Load() || done != ran.Load() {
			t.Fatalf("accepted %d, ran %d, ran by the end of Close %d", accepted.Load(), ran.Load(), done)
		}
	}
}

func TestNeverMoreJobsAtOnceThanWorkers(t *testing.T) {
	p := New(3)
	var now, most atomic.Int64
	for range 300 {
		_ = p.Submit(func() {
			n := now.Add(1)
			for old := most.Load(); n > old && !most.CompareAndSwap(old, n); old = most.Load() {
			}
			now.Add(-1)
		})
	}
	p.Close()
	if most.Load() > 3 {
		t.Fatalf("%d jobs ran at once", most.Load())
	}
}

func TestSubmitAfterClose(t *testing.T) {
	p := New(1)
	p.Close()
	p.Close()
	if err := p.Submit(func() {}); !errors.Is(err, ErrClosed) {
		t.Fatalf("got %v", err)
	}
}
