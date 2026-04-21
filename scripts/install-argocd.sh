#!/usr/bin/env bash
# install-argocd.sh — Installs Argo CD on the kind cluster
set -euo pipefail

echo "==> Installing Argo CD..."
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

echo "==> Waiting for Argo CD to be ready (this takes ~2 min)..."
kubectl wait --for=condition=available deployment/argocd-server -n argocd --timeout=180s

echo "==> Patching Argo CD service to NodePort for local access..."
kubectl patch svc argocd-server -n argocd -p '{"spec": {"type": "NodePort"}}'

echo "==> Applying demo-app Argo CD application..."
echo "  NOTE: Edit argocd/app.yaml and set your repo URL first!"
echo "  Then run: kubectl apply -f argocd/app.yaml"

echo ""
ARGOCD_PASSWORD=$(kubectl get secret argocd-initial-admin-secret -n argocd \
  -o jsonpath="{.data.password}" | base64 -d)
echo "==> Argo CD is ready."
echo "  Access:   kubectl port-forward svc/argocd-server -n argocd 8443:443"
echo "  URL:      https://localhost:8443"
echo "  Username: admin"
echo "  Password: $ARGOCD_PASSWORD"
