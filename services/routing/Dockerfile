# Build from the repo folder: docker build -f services/routing/Dockerfile .
FROM golang:1.27-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY proto proto
COPY services/shared services/shared
COPY services/routing services/routing
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /routing ./services/routing

FROM scratch
COPY --from=build /routing /routing
USER 10001
ENV ROUTING_ADDR=:50051 MAP_FILE=/data/roadmap.bin COSTS_FILE=/data/costs.bin
EXPOSE 50051
ENTRYPOINT ["/routing"]
