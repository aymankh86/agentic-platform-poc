#!/usr/bin/env bash
# simulate-failure.sh — Breaks the demo-app deployment to trigger the Cluster Doctor
set -euo pipefail

NAMESPACE="demo-app"

echo "==> Simulating a broken deployment..."
kubectl apply -f k8s/broken-deployment.yaml

echo ""
echo "==> Watching pods enter a failure state (Ctrl+C when you see errors)..."
kubectl get pods -n "$NAMESPACE" -w &
WATCH_PID=$!
sleep 15
kill "$WATCH_PID" 2>/dev/null || true

echo ""
echo "==> Deployment is degraded. Now run the Cluster Doctor:"
echo ""
echo "  python cluster-doctor/doctor.py --namespace $NAMESPACE --app demo-app --verbose"
echo ""
echo "==> To restore to the working state:"
echo ""
echo "  kubectl apply -f k8s/deployment.yaml"
