// Package pool runs jobs on a fixed number of workers.
//
// One request needs up to nine searches. Without a limit, 100 requests would start 900 searches at once
// and all of them would be slow. The pool keeps the number of running searches equal to the workers.
package pool

import (
	"errors"
	"sync"
)

var ErrClosed = errors.New("pool is closed")

type Pool struct {
	jobs    chan func()
	workers sync.WaitGroup

	mu     sync.RWMutex // guards closed, and stops Close while a Submit is halfway through
	closed bool
}

func New(workers int) *Pool {
	p := &Pool{jobs: make(chan func(), workers)}
	for range workers {
		p.workers.Go(func() {
			for job := range p.jobs { // ends when the channel is closed AND empty
				job()
			}
		})
	}
	return p
}

// Submit hands over a job, waiting if every worker is busy. If it returns nil, the job will run, even if
// Close is called straight afterwards.
func (p *Pool) Submit(job func()) error {
	p.mu.RLock()
	defer p.mu.RUnlock()
	if p.closed {
		return ErrClosed
	}
	p.jobs <- job
	return nil
}

// Close stops new jobs, then waits until every accepted job has finished. Calling it twice is fine.
//
// No job is lost: the lock waits for any Submit in progress, so nothing is sent after the channel closes,
// and workers empty the channel before they stop.
func (p *Pool) Close() {
	p.mu.Lock()
	if !p.closed {
		p.closed = true
		close(p.jobs)
	}
	p.mu.Unlock()
	p.workers.Wait()
}
