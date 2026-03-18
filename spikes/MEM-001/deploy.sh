#!/bin/bash
# Milvus Helm Deployment Script
# This script helps deploy Milvus to Kubernetes using Helm

set -e

NAMESPACE="milvus"
RELEASE_NAME="milvus"
MODE="${1:-standalone}"  # standalone or cluster

echo "=========================================="
echo "Milvus Helm Deployment Script"
echo "=========================================="
echo "Mode: $MODE"
echo "Namespace: $NAMESPACE"
echo "Release: $RELEASE_NAME"
echo ""

# Check if kubectl is available
if ! command -v kubectl &> /dev/null; then
    echo "❌ kubectl is not installed or not in PATH"
    exit 1
fi

# Check if helm is available
if ! command -v helm &> /dev/null; then
    echo "❌ helm is not installed or not in PATH"
    exit 1
fi

# Add Milvus Helm repository
echo "📦 Adding Milvus Helm repository..."
helm repo add milvus https://milvus-io.github.io/milvus-helm/
helm repo update

# Create namespace if it doesn't exist
echo "📁 Creating namespace '$NAMESPACE'..."
kubectl create namespace $NAMESPACE --dry-run=client -o yaml | kubectl apply -f -

# Deploy based on mode
if [ "$MODE" == "standalone" ]; then
    echo "🚀 Deploying Milvus in standalone mode..."
    helm install $RELEASE_NAME milvus/milvus \
        --namespace $NAMESPACE \
        --set etcd.replicas=1 \
        --set minio.mode=standalone \
        --set standalone.resources.requests.memory=2Gi \
        --set standalone.resources.requests.cpu=1
elif [ "$MODE" == "cluster" ]; then
    echo "🚀 Deploying Milvus in cluster mode..."
    helm install $RELEASE_NAME milvus/milvus \
        --namespace $NAMESPACE \
        --set cluster.enabled=true \
        --set etcd.replicas=3 \
        --set minio.mode=distributed \
        --set proxy.replicas=2 \
        --set queryNode.replicas=2 \
        --set dataNode.replicas=2
else
    echo "❌ Invalid mode: $MODE (use 'standalone' or 'cluster')"
    exit 1
fi

# Wait for deployment
echo ""
echo "⏳ Waiting for Milvus to be ready..."
kubectl wait --for=condition=ready pod -l app.kubernetes.io/name=milvus -n $NAMESPACE --timeout=300s

# Get service information
echo ""
echo "✅ Milvus deployed successfully!"
echo ""
echo "📋 Service Information:"
kubectl get svc -n $NAMESPACE

echo ""
echo "📋 Pod Status:"
kubectl get pods -n $NAMESPACE

echo ""
echo "🔗 To access Milvus locally, use port forwarding:"
echo "   kubectl port-forward -n $NAMESPACE svc/$RELEASE_NAME 19530:19530"
echo ""
echo "📝 Connection details:"
echo "   Host: localhost (with port-forward) or $RELEASE_NAME.$NAMESPACE.svc.cluster.local"
echo "   Port: 19530"
