#!/bin/bash
# Checks every Kubernetes file against the official description of each kind of object. Starts nothing.
# Needs helm, kubectl and kubeconform. GitHub runs this on every push.
set -euo pipefail
cd "$(dirname "$0")/../.."
helm lint --quiet --strict deploy/helm/saafroute
{
  helm template saafroute deploy/helm/saafroute --namespace saafroute
  echo "---"
  kubectl kustomize --load-restrictor LoadRestrictionsNone deploy/kubernetes
} | kubeconform -strict -summary
