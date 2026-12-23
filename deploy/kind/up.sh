#!/bin/bash
# Runs all of SaafRoute in a small Kubernetes on this laptop. Start it with ./start.sh cluster, which first makes the road
# data. Safe to run again: it only changes what is different.
#
#   ./start.sh cluster         bring everything up
#   ./start.sh cluster stop    remove the cluster, with the accounts and reports made in it
set -euo pipefail
cd "$(dirname "$0")/../.."
source deploy/kind/common.sh
need kind; need helm; need kubectl
PYTHON="${PYTHON:-.venv/bin/python}"
docker info >/dev/null 2>&1 || { echo "Docker isn't running. Open Docker Desktop and try again."; exit 1; }
exists() { kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; }

if [ "${1:-}" = stop ]; then
  if exists; then kind delete cluster --name "$CLUSTER"; else echo "The cluster isn't running."; fi
  exit 0
fi
BEGAN=$SECONDS

# 1. Make room. The Compose version uses the same ports and a lot of memory. Its data stays.
if [ "$(docker info -f '{{.MemTotal}}')" -lt 7000000000 ]; then
  echo "Docker has less than 7 GB of memory. Give it 8 GB in Docker Desktop: Settings, Resources."; exit 1
fi
if ! exists; then
  docker compose -f deploy/compose/compose.yaml stop
  for port in 8000 8180 8126 3300; do
    "$PYTHON" -c 'import socket, sys; s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", int(sys.argv[1])))' "$port" 2>/dev/null \
      || { echo "Port $port is in use. If ./start.sh is running in another window, stop it there with Control+C first."; exit 1; }
  done
fi

# 2. The road data goes in a folder of its own, with only what the services need. The police file is not among it.
DATA="$PWD/data/raw/cluster"
mkdir -p "$DATA"
"$PYTHON" -m services.environment.export_map
for file in road_costs.parquet road_junctions.parquet build_facts.json blackspots.json osm_places.json roadmap.bin; do
  cp "data/raw/$file" "$DATA/$file"
done

# 3. The cluster itself: one node that manages, two that work
if ! exists; then
  echo "Making the cluster (a few minutes the first time)"
  sed "s|__DATA__|$DATA|" deploy/kind/cluster.yaml | kind create cluster --name "$CLUSTER" --config - --wait 3m
fi

# 4. Our images. The version is the image's own fingerprint, so only a service that changed is restarted.
VERSIONS=() IMAGES=()
for service in gateway routing recommendation environment agents; do
  echo "Building $service"
  # Without "provenance" the image is one plain file, which is what kind can load.
  docker build --quiet --provenance=false -f "services/$service/Dockerfile" -t "saafroute/$service:local" . >/dev/null
  version="$(docker image inspect -f '{{.Id}}' "saafroute/$service:local" | cut -c8-19)"
  docker tag "saafroute/$service:local" "saafroute/$service:$version"
  IMAGES+=("saafroute/$service:$version") VERSIONS+=(--set-string "images.$service=$version")
done
kind load docker-image --name "$CLUSTER" --nodes "$CLUSTER-worker,$CLUSTER-worker2" "${IMAGES[@]}"

# 5. The ready-made parts. metrics-server measures how busy each copy is, which the autoscaler needs.
echo "Starting PostgreSQL, Redis, Kafka, Keycloak, Mailpit and Grafana (they are downloaded the first time)"
helm upgrade --install metrics-server metrics-server --repo https://kubernetes-sigs.github.io/metrics-server/ --version 3.14.0 \
  --kube-context "kind-$CLUSTER" --namespace kube-system --set 'args={--kubelet-insecure-tls}' >/dev/null
kubectl kustomize --load-restrictor LoadRestrictionsNone deploy/kubernetes | kube apply --server-side --force-conflicts -f - >/dev/null

# Keys go straight from .env into the cluster. They are never printed or written to a file.
from_env() { # names to take. Removes quotes around a value, and skips empty ones
  while IFS='=' read -r name value; do
    value="${value%\"}"; value="${value#\"}"
    [ -z "$value" ] || printf '%s=%s\n' "$name" "$value"
  done < <(grep -E "^($1)=" .env || true)
}
secret() { kube create secret generic "$1" --from-env-file=/dev/stdin --dry-run=client -o yaml | kube apply --server-side --force-conflicts -f - >/dev/null; }
from_env OPENAQ_API_KEY | secret openaq
from_env 'GROQ_API_KEY|INCIDENT_MODEL|ASSISTANT_MODEL' | secret model
# A different database password for every service, made once. PostgreSQL waits until they are here.
if ! kube get secret passwords >/dev/null 2>&1; then
  for who in POSTGRES ENVIRONMENT RECOMMENDATION AGENTS KEYCLOAK; do printf '%s_PASSWORD=%s\n' "$who" "$(openssl rand -hex 24)"; done | secret passwords
fi
INBOX=""
if [ -n "$(from_env SMTP_HOST)" ]; then
  from_env 'SMTP_HOST|SMTP_PORT|SMTP_USER|SMTP_PASSWORD|SMTP_FROM' | secret mail
else
  INBOX="http://localhost:8126"
  printf 'SMTP_HOST=mailpit\nSMTP_PORT=1025\n' | secret mail
fi
for part in statefulset/db statefulset/redis statefulset/kafka deployment/keycloak deployment/prometheus deployment/jaeger deployment/grafana deployment/mailpit; do
  kube rollout status "$part" --timeout=30m
done
"$PYTHON" deploy/keycloak/setup.py --demo

# 6. Our own services
echo "Starting our services"
helm upgrade --install saafroute deploy/helm/saafroute --kube-context "kind-$CLUSTER" --namespace saafroute \
  "${VERSIONS[@]}" --set-string "testInbox=$INBOX" >/dev/null
for part in environment-worker routing recommendation gateway environment for-agents agents agents-worker; do
  kube rollout status "deployment/$part" --timeout=10m
done
kube create job --from=cronjob/environment-fetch "first-look-$(date +%s)" >/dev/null    # don't wait an hour for the first air reading
until [ "$(kube get deployment routing -o 'jsonpath={.status.readyReplicas}')" -ge 3 ]; do sleep 2; done

# 7. Can programs only reach what they are allowed to?
deploy/kind/rules.sh

echo
kube get pods --output wide --field-selector status.phase=Running | awk '{print $1, $2, $7}' | column -t
echo
echo "SaafRoute runs in Kubernetes at http://localhost:8000 (ready after $((SECONDS - BEGAN)) seconds)"
echo "How it is doing: http://localhost:3300. Emails: ${INBOX:-they go to real people}"
echo "Demo accounts: ravi@example.com, asha@example.com and reviewer@example.com. Their password is local-only-demo"
echo "Break things on purpose: ./start.sh failures      Stop: ./start.sh cluster stop"
