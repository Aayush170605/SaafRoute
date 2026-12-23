# Build from the repo folder: docker build -f services/gateway/Dockerfile .
# The gateway also serves the web page, so the page is built here too.
FROM node:22-alpine AS page
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web .
RUN npm run build

FROM golang:1.27-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY services/shared services/shared
COPY services/gateway services/gateway
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /gateway ./services/gateway

FROM scratch
COPY --from=build /gateway /gateway
COPY --from=page /web/dist /web
# Needed to check the identity of https addresses, such as a sign-in service on the internet.
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
USER 10001
ENV GATEWAY_ADDR=:8000 WEB_DIR=/web
EXPOSE 8000
ENTRYPOINT ["/gateway"]
