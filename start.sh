#!/bin/bash
# Starts SaafRoute on this laptop. Safe to run again and again: it only does what is missing.
#
#   ./start.sh          set up if needed, start everything, open the map. Control+C stops it.
#   ./start.sh test     run every test instead
#   ./start.sh load     measure how fast the routing service is, with k6
#   ./start.sh fresh    build the map data again, then start
#   ./start.sh cluster  run everything in Kubernetes instead (needs kind and helm). "cluster stop" removes it
#   ./start.sh failures break things on purpose while people ask for routes, and write down what happens
#
# With Docker open you get everything: accounts, saved answers, reports and email. Without Docker you can still
# plan trips as a guest.
# To skip Docker: NO_DOCKER=1 ./start.sh        It never touches Git, and never prints your keys.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONWARNINGS=ignore PYTHONUNBUFFERED=1 PATH="/opt/homebrew/bin:/usr/local/go/bin:$PATH"
PYTHON=.venv/bin/python
MODE="${1:-run}"
PORT="${PORT:-8000}"
export ROUTING_ADDR="${ROUTING_ADDR:-127.0.0.1:50051}"
RECOMMENDATION_PORT="${RECOMMENDATION_PORT:-8001}"
ENVIRONMENT_PORT="${ENVIRONMENT_PORT:-8002}"
DOOR_PORT="${DOOR_PORT:-8003}"          # where the agents may look at roads and propose. Nothing else
AGENTS_PORT="${AGENTS_PORT:-8004}"
export RECOMMENDATION_URL="http://127.0.0.1:$RECOMMENDATION_PORT" ENVIRONMENT_URL="http://127.0.0.1:$ENVIRONMENT_PORT"
export FOR_AGENTS_URL="http://127.0.0.1:$DOOR_PORT" AGENTS_URL="http://127.0.0.1:$AGENTS_PORT" GATEWAY_URL="http://127.0.0.1:$PORT"

case "$MODE" in run|test|load|fresh|cluster|failures) ;; *) echo "Use: ./start.sh, or add test, load, fresh, cluster or failures"; exit 1 ;; esac
need() { command -v "$1" >/dev/null || { echo "$2 is missing. Run: $3"; exit 1; }; }
if [ "$MODE" = cluster ] && [ "${2:-}" = stop ]; then exec deploy/kind/up.sh stop; fi
need go "Go" "brew install go"
need npm "Node.js" "brew install node"
if [ "$MODE" = failures ]; then exec "$PYTHON" tests/failures/run.py "${@:2}"; fi

# 1. Python packages, in their own folder. Installed again only when a list changes.
if [ ! -x "$PYTHON" ]; then
  need python3.12 "Python 3.12" "brew install python@3.12"
  echo "Setting up Python (first time only)"
  python3.12 -m venv .venv
fi
LISTS="services/requirements.txt services/environment/requirements.txt services/recommendation/requirements.txt services/agents/requirements.txt"
if ! cat $LISTS | cmp -s - .venv/installed.txt; then
  echo "Installing Python packages (a few minutes the first time)"
  "$PYTHON" -m pip install --quiet --disable-pip-version-check -r services/requirements.txt
  cat $LISTS > .venv/installed.txt
fi

# 2. A place for your keys. Everything except live air works without one.
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Made .env. Add your free OpenAQ key there to see live air readings."
fi

# 3. Road data, the Go programs and the web page
if [ "$MODE" = fresh ]; then "$PYTHON" -m services.environment.build --fresh; else "$PYTHON" -m services.environment.build; fi
if [ "$MODE" = cluster ]; then exec deploy/kind/up.sh; fi
go build -o bin/routing ./services/routing
go build -o bin/gateway ./services/gateway
if ! cmp -s web/package-lock.json web/node_modules/.installed.json; then
  echo "Installing web packages"
  (cd web && npm ci --silent --no-fund --no-audit && cp package-lock.json node_modules/.installed.json)
fi
(cd web && npm run --silent build -- --logLevel warn)

# 4. Tests
if [ "$MODE" = test ]; then
  "$PYTHON" -m services.environment.worker --once
  echo "Testing Go, Python and the web page side by side"
  LOGS="$(mktemp -d)"
  (go vet ./... && go test -race ./...) > "$LOGS/go" 2>&1 & A=$!
  "$PYTHON" -m pytest -q services prototype > "$LOGS/python" 2>&1 & B=$!
  (cd web && npm test) > "$LOGS/web" 2>&1 & C=$!
  RESULT=0
  for part in "$A go" "$B python" "$C web"; do
    set -- $part
    if wait "$1"; then echo "$2: passed"; else echo "$2: FAILED"; cat "$LOGS/$2"; RESULT=1; fi
  done
  rm -r "$LOGS"
  exit $RESULT
fi

# 5. The ready-made parts, if Docker is open: PostgreSQL, Redis, Keycloak (sign-in), Kafka (messages between services),
#    Mailpit (catches emails) and Grafana (shows how it is doing)
ENVIRONMENT_DB="" RECOMMENDATION_DB="" AGENTS_DB="" SIGN_IN="" INBOX=""
if [ -z "${NO_DOCKER:-}" ] && [ "$MODE" != load ] && docker info >/dev/null 2>&1; then
  if docker ps --format '{{.Names}}' | grep -qx saafroute-control-plane; then
    echo "SaafRoute is already running in Kubernetes: http://localhost:$PORT. To stop that first: ./start.sh cluster stop"; exit 1
  fi
  echo "Starting PostgreSQL, Redis, Keycloak, Kafka, Mailpit and Grafana (a few minutes the first time)"
  # Only the mail settings and the admin login leave .env here. They are never printed.
  while IFS='=' read -r name value; do
    value="${value%\"}"; value="${value#\"}"
    [ -z "$value" ] || export "$name=$value"
  done < <(grep -E '^(SMTP_(HOST|PORT|USER|PASSWORD|FROM)|ADMIN_(EMAIL|PASSWORD))=' .env || true)
  if [ -z "${SMTP_HOST:-}" ]; then export SMTP_HOST=127.0.0.1 SMTP_PORT=1126; INBOX="http://localhost:8126"; fi
  export WEB_URL="http://localhost:$PORT"
  if docker compose -f deploy/compose/compose.yaml up -d --wait --remove-orphans && "$PYTHON" deploy/keycloak/setup.py --demo; then
    ENVIRONMENT_DB="postgresql://environment:local-only@127.0.0.1:5433/saafroute"
    RECOMMENDATION_DB="postgresql://recommendation:local-only@127.0.0.1:5433/saafroute"
    AGENTS_DB="postgresql://agents:local-only@127.0.0.1:5433/saafroute"
    SIGN_IN="http://localhost:8180/realms/saafroute"
    export REDIS_URL="redis://127.0.0.1:6380/0" KAFKA_BROKERS="127.0.0.1:9094" DATABASE_PAGE="http://127.0.0.1:8281"
    export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT="http://127.0.0.1:14318/v1/traces"
    export OTEL_EXPORTER_OTLP_METRICS_ENDPOINT="http://127.0.0.1:9390/api/v1/otlp/v1/metrics"
  else
    echo "They didn't start, so SaafRoute will run for guests only, using files."
  fi
fi

# 6. The services. Control+C, or one of them stopping, stops them all.
PIDS=()
finish() {
  trap - EXIT INT TERM
  [ ${#PIDS[@]} -gt 0 ] || return 0
  exec 2>/dev/null                       # or this window would call every part that we stop "Terminated", as if something went wrong
  kill "${PIDS[@]}" || true
  for _ in $(seq 150); do kill -0 "${PIDS[@]}" || break; sleep 0.1; done   # up to 15 seconds to finish their work
  kill -9 "${PIDS[@]}" || true                                             # never leave one behind
  wait || true
}
trap finish EXIT
trap 'exit 0' INT TERM
wait_for() { # address, name
  for _ in $(seq 120); do
    curl -fs -o /dev/null "$1" && return
    for pid in "${PIDS[@]}"; do kill -0 "$pid" 2>/dev/null || { echo "$2 stopped. The reason is above."; exit 1; }; done
    sleep 0.5
  done
  echo "$2 took too long to start"; exit 1
}
# Try to use each port for a moment. That also notices programs of other users, which lsof can't see.
for p in "$PORT" "$RECOMMENDATION_PORT" "$ENVIRONMENT_PORT" "$DOOR_PORT" "$AGENTS_PORT" "${ROUTING_ADDR##*:}"; do
  "$PYTHON" -c 'import socket, sys; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", int(sys.argv[1])))' "$p" 2>/dev/null \
    || { echo "Port $p is already in use. Is SaafRoute running in another window? Or try: PORT=8010 ./start.sh"; exit 1; }
done
if [ "$MODE" = load ]; then
  "$PYTHON" -m services.environment.worker --once      # finish this first, or it would slow down the measurement
else
  DATABASE_URL="$ENVIRONMENT_DB" "$PYTHON" -m services.environment.worker & PIDS+=($!)
fi
for _ in $(seq 120); do [ -f data/raw/costs.bin ] && break; sleep 0.5; done
bin/routing & PIDS+=($!)
SERVE="$PYTHON -m uvicorn --log-level warning --no-access-log --timeout-keep-alive 75"
if [ "$MODE" = load ]; then
  $SERVE --port "$RECOMMENDATION_PORT" services.recommendation.app:app & PIDS+=($!)
  wait_for "$RECOMMENDATION_URL/ready" "Routing"
else
  DATABASE_URL="$ENVIRONMENT_DB" $SERVE --port "$ENVIRONMENT_PORT" services.environment.api:app & PIDS+=($!)
  DATABASE_URL="$RECOMMENDATION_DB" $SERVE --port "$RECOMMENDATION_PORT" services.recommendation.app:app & PIDS+=($!)
  if [ -n "$AGENTS_DB" ]; then           # they are for people with an account, so guests-only doesn't need them
    DATABASE_URL="$ENVIRONMENT_DB" $SERVE --port "$DOOR_PORT" services.environment.for_agents:app & PIDS+=($!)
    DATABASE_URL="$AGENTS_DB" $SERVE --port "$AGENTS_PORT" services.agents.api:app & PIDS+=($!)
    DATABASE_URL="$AGENTS_DB" "$PYTHON" -m services.agents.worker & PIDS+=($!)
  fi
  GATEWAY_ADDR="127.0.0.1:$PORT" OIDC_ISSUER="$SIGN_IN" TEST_INBOX="$INBOX" WEB_DIR=web/dist bin/gateway & PIDS+=($!)
  wait_for "$ENVIRONMENT_URL/ready" "The environment service"
  wait_for "http://127.0.0.1:$PORT/api/ready" "SaafRoute"
fi

if [ "$MODE" = load ]; then
  need k6 "k6" "brew install k6"
  k6 run --quiet load/routing.js
  exit 0
fi
echo
echo "SaafRoute is running at http://localhost:$PORT"
if [ -n "$SIGN_IN" ]; then
  echo "Demo accounts: ravi@example.com, asha@example.com and reviewer@example.com. Their password is local-only-demo"
  echo "Or make your own account with any email address and a password. It is kept only on this laptop"
  echo "How it is doing (requests, errors, times, data age): http://localhost:3300"
  echo "The database, to look at: http://localhost:$PORT/database. Accounts: http://localhost:8180. Both open with ADMIN_EMAIL and ADMIN_PASSWORD from .env"
  if ! grep -qE '^(GROQ_API_KEY=.|MODEL_PROVIDER="?ollama)' .env; then echo "No GROQ_API_KEY in .env, so the trip assistant and the notice reader can't answer"; fi
  if [ -n "$INBOX" ]; then echo "No mail account in .env, so emails don't leave this laptop. Read them at $INBOX"; fi
else
  echo "Guests only: open Docker and start again for accounts, reports and email."
fi
echo "Press Control+C to stop."
if [ -z "${NO_BROWSER:-}" ] && command -v open >/dev/null; then open "http://localhost:$PORT"; fi
while :; do
  for pid in "${PIDS[@]}"; do kill -0 "$pid" 2>/dev/null || { echo "One part stopped, so everything will stop. The reason is above."; exit 1; }; done
  sleep 2
done
