// Package server answers gRPC requests.
package server

import (
	"context"
	"errors"
	"math"
	"time"

	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
	"google.golang.org/protobuf/types/known/timestamppb"

	pb "github.com/Aayush170605/SaafRoute/proto/routingpb"
	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/routes"
)

const (
	defaultLimit = 0.30
	maxLimit     = 1.0
	maxGap       = 1000.0 // metres from the asked place to our nearest junction
)

type Server struct {
	pb.UnimplementedRoutingServer
	Finder *routes.Finder
	Costs  *costs.Store
	Now    func() time.Time
}

func bad(format string, a ...any) error { return status.Errorf(codes.InvalidArgument, format, a...) }

func (s *Server) FindRoutes(ctx context.Context, q *pb.FindRoutesRequest) (*pb.FindRoutesReply, error) {
	now := s.Costs.Current() // read once, so the whole answer uses one version
	start, startGap, err := s.junction("start", q.GetStart())
	if err != nil {
		return nil, err
	}
	end, endGap, err := s.junction("end", q.GetEnd())
	if err != nil {
		return nil, err
	}
	if start == end {
		return nil, bad("the start and end are at the same junction, pick places further apart")
	}
	limit := q.GetLimit()
	if math.IsNaN(limit) || limit < 0 || limit > maxLimit {
		return nil, bad("limit must be between 0 and %g", maxLimit)
	}
	if limit == 0 {
		limit = defaultLimit
	}
	state := q.GetTraffic()
	if state == "" {
		at := s.Now()
		if q.GetDeparture() != nil {
			if err := q.GetDeparture().CheckValid(); err != nil {
				return nil, bad("departure: %v", err)
			}
			at = q.GetDeparture().AsTime()
		}
		state = now.At(at)
	}
	table := now.Table(state)
	if table == nil {
		return nil, bad("traffic must be quiet, usual or jammed")
	}

	found, err := s.Finder.Find(ctx, table, start, end, limit)
	switch {
	case errors.Is(err, routes.ErrNoRoute):
		return nil, status.Error(codes.NotFound, err.Error())
	case ctx.Err() != nil:
		return nil, status.FromContextError(ctx.Err()).Err()
	case err != nil:
		return nil, status.Error(codes.Unavailable, err.Error())
	}
	reply := &pb.FindRoutesReply{Traffic: state, StartGapMetres: startGap, EndGapMetres: endGap,
		Costs: &pb.CostInfo{Version: now.Version, Created: timestamppb.New(now.Created), Pm25: now.PM25, Pm25Time: now.PM25Time}}
	for i, r := range found {
		reply.Routes = append(reply.Routes, s.route(r, i > 0))
	}
	return reply, nil
}

func (s *Server) junction(which string, p *pb.Point) (int32, float64, error) {
	if p == nil {
		return 0, 0, bad("%s is missing", which)
	}
	if !(math.Abs(p.Lat) <= 90) || !(math.Abs(p.Lon) <= 180) { // also catches "not a number"
		return 0, 0, bad("%s is not a real place", which)
	}
	j, gap := s.Finder.Graph.Nearest(p.Lat, p.Lon)
	if gap > maxGap {
		return 0, 0, bad("%s is outside the map area, Hebbal to Yelahanka", which)
	}
	return j, gap, nil
}

func (s *Server) route(r routes.Route, compared bool) *pb.Route {
	t := r.Totals
	out := &pb.Route{Label: r.Label, Metres: r.Metres, Totals: &pb.Totals{
		Minutes: t[costs.Minutes], Pm25Low: min(t[costs.PMA], t[costs.PMB]), Pm25High: max(t[costs.PMA], t[costs.PMB]),
		Soot: t[costs.Soot], Ultrafine: t[costs.Ultrafine], Crashes: t[costs.Crashes], NoisyMinutes: t[costs.Noisy]}}
	if compared {
		c := r.Change
		out.Change = &pb.Change{Time: c.Time, Pm25: c.PM25, Fumes: c.Fumes, Crashes: c.Crashes, Noise: c.Noise,
			Shared: c.Shared, Different: c.Different}
	}
	for i, road := range r.Roads {
		lat, lon := s.Finder.Graph.Line(road)
		if i > 0 { // each road starts where the last one ended
			lat, lon = lat[1:], lon[1:]
		}
		out.LineLat = append(out.LineLat, lat...)
		out.LineLon = append(out.LineLon, lon...)
	}
	for _, p := range r.Stops {
		out.Stops = append(out.Stops, stop(p))
	}
	return out
}

func stop(p graph.Point2) *pb.Point { return &pb.Point{Lat: p.Lat, Lon: p.Lon} }
