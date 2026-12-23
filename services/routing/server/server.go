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
	maxGap       = 1000.0 // metres from the asked place to our nearest road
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
	start, err := door("start", q.GetStart(), s.Finder.Graph.Leave)
	if err != nil {
		return nil, err
	}
	end, err := door("end", q.GetEnd(), s.Finder.Graph.Arrive)
	if err != nil {
		return nil, err
	}
	if start.Junction == end.Junction {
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

	found, err := s.Finder.Find(ctx, table, routes.Trip{Start: start, End: end}, limit)
	switch {
	case errors.Is(err, routes.ErrNoRoute):
		return nil, status.Error(codes.NotFound, err.Error())
	case ctx.Err() != nil:
		return nil, status.FromContextError(ctx.Err()).Err()
	case err != nil:
		return nil, status.Error(codes.Unavailable, err.Error())
	}
	reply := &pb.FindRoutesReply{Traffic: state, StartGapMetres: start.Metres, EndGapMetres: end.Metres,
		Costs: &pb.CostInfo{Version: now.Version, Created: timestamppb.New(now.Created), Pm25: now.PM25, Pm25Time: now.PM25Time}}
	for i, r := range found {
		reply.Routes = append(reply.Routes, s.route(r, i > 0))
	}
	return reply, nil
}

// door finds where a trip joins the roads, or says what is wrong with the place.
func door(which string, p *pb.Point, find func(lat, lon float64) graph.Door) (graph.Door, error) {
	if p == nil {
		return graph.Door{}, bad("%s is missing", which)
	}
	if !(math.Abs(p.Lat) <= 90) || !(math.Abs(p.Lon) <= 180) { // also catches "not a number"
		return graph.Door{}, bad("%s is not a real place", which)
	}
	d := find(p.Lat, p.Lon)
	if d.Metres > maxGap {
		return graph.Door{}, bad("%s is outside the map area, Hebbal to Yelahanka", which)
	}
	return d, nil
}

func (s *Server) route(r routes.Route, compared bool) *pb.Route {
	t := r.Totals
	out := &pb.Route{Tags: r.Tags, Metres: r.Metres, IntoClosed: r.IntoClosed, Via: r.Via, Totals: &pb.Totals{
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
