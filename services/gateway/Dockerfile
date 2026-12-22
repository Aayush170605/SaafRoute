# Build from the repo folder: docker build -f services/gateway/Dockerfile .
FROM golang:1.27-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY services/gateway services/gateway
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /gateway ./services/gateway

FROM scratch
COPY --from=build /gateway /gateway
# Needed to check the identity of https addresses, such as a sign-in service on the internet.
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
USER 10001
ENV GATEWAY_ADDR=:8000
EXPOSE 8000
ENTRYPOINT ["/gateway"]
