#!/bin/bash
# Tests the network rules with three short-lived programs: two that say they are the agents, and one that nobody knows.
# If a call that should be blocked gets through, this fails.
set -euo pipefail
cd "$(dirname "$0")/../.."
source deploy/kind/common.sh
RESULT=0
check() { # who, then "name:port:open" or "name:port:blocked" for each call
  local who="$1" calls="" answers; shift
  for c in "$@"; do calls="$calls ${c%:*}"; done
  kube delete pod "rules-$who" --ignore-not-found --wait >/dev/null
  # The rules reach a new program a moment after it starts, so it waits first.
  answers="$(kube run "rules-$who" --image=busybox:1.37 --labels="app=$who" --restart=Never --rm --stdin --quiet --command -- \
    sh -c "sleep 8; for c in $calls; do if nc -z -w 3 \${c%:*} \${c#*:}; then echo \$c:open; else echo \$c:blocked; fi; done" </dev/null)"
  for c in "$@"; do
    if grep -qx "$c" <<<"$answers"; then echo "  ok: $who to ${c%%:*} is ${c##*:}"; else echo "  WRONG: $who to ${c%%:*} should be ${c##*:}"; RESULT=1; fi
  done
}
echo "Testing the network rules"
check agents gateway:8000:open db:5432:open for-agents:8003:blocked environment:8002:blocked recommendation:8001:blocked routing:50051:blocked kafka:9092:blocked redis:6379:blocked
check agents-worker for-agents:8003:open db:5432:open environment:8002:blocked recommendation:8001:blocked routing:50051:blocked gateway:8000:blocked kafka:9092:blocked
check stranger kafka:9092:blocked db:5432:blocked for-agents:8003:blocked agents:8004:blocked environment:8002:blocked recommendation:8001:blocked gateway:8000:open
exit $RESULT
