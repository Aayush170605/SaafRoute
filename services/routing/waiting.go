package main

import (
	"context"

	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"

	pb "github.com/Aayush170605/SaafRoute/proto/routingpb"
)

// waiting refuses requests until the map and costs are loaded.
type waiting struct {
	pb.UnimplementedRoutingServer
	next  pb.RoutingServer
	ready chan struct{}
}

func (w *waiting) FindRoutes(ctx context.Context, q *pb.FindRoutesRequest) (*pb.FindRoutesReply, error) {
	select {
	case <-w.ready:
		return w.next.FindRoutes(ctx, q)
	default:
		return nil, status.Error(codes.Unavailable, "still loading the road map")
	}
}
