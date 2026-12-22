package main

import (
	"context"
	"log/slog"
	"strings"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/metadata"
	"google.golang.org/grpc/status"
)

// writeLog writes one line for each request, with the number the gateway gave it. Never the start or end.
func writeLog(ctx context.Context, request any, call *grpc.UnaryServerInfo, next grpc.UnaryHandler) (any, error) {
	began := time.Now()
	reply, err := next(ctx, request)
	if strings.HasPrefix(call.FullMethod, "/grpc.health") {
		return reply, err
	}
	id := "-"
	if head, ok := metadata.FromIncomingContext(ctx); ok && len(head.Get("x-request-id")) == 1 {
		id = head.Get("x-request-id")[0]
	}
	slog.Info("request", "request_id", id, "call", call.FullMethod, "code", status.Code(err).String(), "ms", time.Since(began).Milliseconds())
	return reply, err
}
