# Shared by the scripts in this folder. Every command names our own cluster, so none of them can touch another one.
CLUSTER=saafroute
kube() { kubectl --context "kind-$CLUSTER" --namespace saafroute "$@"; }
need() { command -v "$1" >/dev/null || { echo "$1 is missing. Run: brew install $1"; exit 1; }; }
