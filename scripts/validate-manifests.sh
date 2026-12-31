#!/usr/bin/env bash
# Build every Kustomization and check the result against the Kubernetes and CRD schemas.
# Needs kustomize, helm and kubeconform.
set -euo pipefail
cd "$(dirname "$0")/.."

KUBERNETES_VERSION=1.37.3 # the version that the cluster runs
KUBERNETES_SCHEMAS=https://raw.githubusercontent.com/yannh/kubernetes-json-schema/d1c4696e4196b30341bd6831f1eaead0585ce936
CRD_SCHEMAS=https://raw.githubusercontent.com/datreeio/CRDs-catalog/30883252474b5f2f5eba6a187d7bdc40da0678da

cache=$(mktemp -d)
trap 'rm -rf "$cache"' EXIT
failed=0

# Usage: check NAME COMMAND... where COMMAND prints manifests.
check() {
  local name=$1
  shift
  echo "== $name"
  # A resource without a schema is an error, so a mistyped kind cannot pass.
  "$@" | kubeconform -strict -summary -cache "$cache" \
    -kubernetes-version "$KUBERNETES_VERSION" \
    -schema-location "$KUBERNETES_SCHEMAS/{{.NormalizedKubernetesVersion}}-standalone{{.StrictSuffix}}/{{.ResourceKind}}{{.KindSuffix}}.json" \
    -schema-location "$CRD_SCHEMAS/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json" ||
    failed=1
}

while IFS= read -r file; do
  check "$(dirname "$file")" kustomize build "$(dirname "$file")"
done < <(git ls-files '*kustomization.yaml')

check bootstrap cat bootstrap/root-application.yaml
check applications/mathprep-previews/chart \
  helm template mathprep-pr-1 applications/mathprep-previews/chart --set-string pullRequest=1,commit=0000000

exit "$failed"
