#!/usr/bin/env bash
# setup-cluster.sh — Bootstraps a local kind cluster for the POC
set -euo pipefail

CLUSTER_NAME="agentic-poc"
NAMESPACE="demo-app"

echo "==> Checking prerequisites..."
for cmd in kind kubectl docker; do
  if ! command -v "$cmd" &>/dev/null; then
    echo "ERROR: '$cmd' is not installed. Install it first."
    echo "  kind:    https://kind.sigs.k8s.io/docs/user/quick-start/#installation"
    echo "  kubectl: https://kubernetes.io/docs/tasks/tools/"
    echo "  docker:  https://docs.docker.com/get-docker/"
    exit 1
  fi
done

echo "==> Creating kind cluster: $CLUSTER_NAME"
if kind get clusters | grep -q "^$CLUSTER_NAME$"; then
  echo "  Cluster already exists, skipping."
else
  kind create cluster --name "$CLUSTER_NAME"
fi

echo "==> Using cluster context..."
kubectl cluster-info --context "kind-$CLUSTER_NAME"

echo "==> Building demo-app Docker image..."
docker build -t demo-app:1.0.0 ./app/
kind load docker-image demo-app:1.0.0 --name "$CLUSTER_NAME"

echo "==> Deploying demo-app..."
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

echo "==> Waiting for deployment to be ready..."
kubectl rollout status deployment/demo-app -n "$NAMESPACE" --timeout=60s

echo ""
echo "✓ Cluster ready. Demo app is running."
echo ""
echo "  Test it: kubectl port-forward svc/demo-app 8080:80 -n $NAMESPACE"
echo "  Then:    curl http://localhost:8080/"
