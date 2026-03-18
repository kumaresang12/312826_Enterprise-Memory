# Milvus Helm Deployment Script for PowerShell
# This script helps deploy Milvus to Kubernetes using Helm

param(
    [string]$Mode = "standalone"  # standalone or cluster
)

$Namespace = "milvus"
$ReleaseName = "milvus"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Milvus Helm Deployment Script" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Mode: $Mode" -ForegroundColor Yellow
Write-Host "Namespace: $Namespace" -ForegroundColor Yellow
Write-Host "Release: $ReleaseName" -ForegroundColor Yellow
Write-Host ""

# Check if kubectl is available
try {
    $null = Get-Command kubectl -ErrorAction Stop
} catch {
    Write-Host "❌ kubectl is not installed or not in PATH" -ForegroundColor Red
    exit 1
}

# Check if helm is available
try {
    $null = Get-Command helm -ErrorAction Stop
} catch {
    Write-Host "❌ helm is not installed or not in PATH" -ForegroundColor Red
    exit 1
}

# Add Milvus Helm repository
Write-Host "📦 Adding Milvus Helm repository..." -ForegroundColor Green
helm repo add milvus https://milvus-io.github.io/milvus-helm/
helm repo update

# Create namespace if it doesn't exist
Write-Host "📁 Creating namespace '$Namespace'..." -ForegroundColor Green
kubectl create namespace $Namespace --dry-run=client -o yaml | kubectl apply -f -

# Deploy based on mode
if ($Mode -eq "standalone") {
    Write-Host "🚀 Deploying Milvus in standalone mode..." -ForegroundColor Green
    helm install $ReleaseName milvus/milvus `
        --namespace $Namespace `
        --set etcd.replicas=1 `
        --set minio.mode=standalone `
        --set standalone.resources.requests.memory=2Gi `
        --set standalone.resources.requests.cpu=1
} elseif ($Mode -eq "cluster") {
    Write-Host "🚀 Deploying Milvus in cluster mode..." -ForegroundColor Green
    helm install $ReleaseName milvus/milvus `
        --namespace $Namespace `
        --set cluster.enabled=true `
        --set etcd.replicas=3 `
        --set minio.mode=distributed `
        --set proxy.replicas=2 `
        --set queryNode.replicas=2 `
        --set dataNode.replicas=2
} else {
    Write-Host "❌ Invalid mode: $Mode (use 'standalone' or 'cluster')" -ForegroundColor Red
    exit 1
}

# Wait for deployment
Write-Host ""
Write-Host "⏳ Waiting for Milvus to be ready..." -ForegroundColor Yellow
kubectl wait --for=condition=ready pod -l app.kubernetes.io/name=milvus -n $Namespace --timeout=300s

# Get service information
Write-Host ""
Write-Host "✅ Milvus deployed successfully!" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Service Information:" -ForegroundColor Cyan
kubectl get svc -n $Namespace

Write-Host ""
Write-Host "📋 Pod Status:" -ForegroundColor Cyan
kubectl get pods -n $Namespace

Write-Host ""
Write-Host "🔗 To access Milvus locally, use port forwarding:" -ForegroundColor Yellow
Write-Host "   kubectl port-forward -n $Namespace svc/$ReleaseName 19530:19530" -ForegroundColor White
Write-Host ""
Write-Host "📝 Connection details:" -ForegroundColor Yellow
Write-Host "   Host: localhost (with port-forward) or $ReleaseName.$Namespace.svc.cluster.local" -ForegroundColor White
Write-Host "   Port: 19530" -ForegroundColor White
