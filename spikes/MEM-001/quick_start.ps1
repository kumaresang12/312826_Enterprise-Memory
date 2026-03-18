# Quick Start Script for Milvus Spike
# This script helps you get started quickly

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Milvus Spike - Quick Start" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

# Check if Docker is available
$dockerAvailable = $false
if (Get-Command docker -ErrorAction SilentlyContinue) {
    $dockerAvailable = $true
    Write-Host "✅ Docker is available" -ForegroundColor Green
} else {
    Write-Host "⚠️  Docker not found" -ForegroundColor Yellow
}

# Check if kubectl is available
$kubectlAvailable = $false
if (Get-Command kubectl -ErrorAction SilentlyContinue) {
    $kubectlAvailable = $true
    Write-Host "✅ kubectl is available" -ForegroundColor Green
} else {
    Write-Host "⚠️  kubectl not found" -ForegroundColor Yellow
}

# Check if Python is available
$pythonAvailable = $false
if (Get-Command python -ErrorAction SilentlyContinue) {
    $version = python --version 2>&1
    if ($version -match "Python 3\.(10|11|12|13)") {
        $pythonAvailable = $true
        Write-Host "✅ Python is available: $version" -ForegroundColor Green
    } else {
        Write-Host "⚠️  Python version too old: $version (need 3.10+)" -ForegroundColor Yellow
    }
} else {
    Write-Host "❌ Python not found" -ForegroundColor Red
    Write-Host "   Please install Python 3.10 or higher" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "Choose your deployment method:" -ForegroundColor Cyan
Write-Host "1. Docker (Simplest - Recommended for beginners)" -ForegroundColor White
Write-Host "2. Kubernetes with Helm (What the spike requires)" -ForegroundColor White
Write-Host ""

$choice = Read-Host "Enter your choice (1 or 2)"

if ($choice -eq "1") {
    Write-Host ""
    Write-Host "Setting up with Docker..." -ForegroundColor Green
    
    if (-not $dockerAvailable) {
        Write-Host "❌ Docker is required but not found" -ForegroundColor Red
        Write-Host "   Please install Docker Desktop: https://www.docker.com/products/docker-desktop/" -ForegroundColor Yellow
        exit 1
    }
    
    # Check if Milvus container already exists
    $existing = docker ps -a --filter "name=milvus-standalone" --format "{{.Names}}"
    
    if ($existing -eq "milvus-standalone") {
        Write-Host "📦 Milvus container already exists" -ForegroundColor Yellow
        $running = docker ps --filter "name=milvus-standalone" --format "{{.Names}}"
        
        if ($running -eq "milvus-standalone") {
            Write-Host "✅ Milvus is already running" -ForegroundColor Green
        } else {
            Write-Host "🚀 Starting Milvus container..." -ForegroundColor Yellow
            docker start milvus-standalone
            Start-Sleep -Seconds 5
        }
    } else {
        Write-Host "🚀 Starting Milvus with Docker..." -ForegroundColor Yellow
        docker run -d --name milvus-standalone -p 19530:19530 -p 9091:9091 milvusdb/milvus:latest
        Write-Host "⏳ Waiting for Milvus to start (this may take a minute)..." -ForegroundColor Yellow
        Start-Sleep -Seconds 30
    }
    
    Write-Host "✅ Milvus should be running on localhost:19530" -ForegroundColor Green
}
elseif ($choice -eq "2") {
    Write-Host ""
    Write-Host "Setting up with Kubernetes..." -ForegroundColor Green
    
    if (-not $kubectlAvailable) {
        Write-Host "❌ kubectl is required but not found" -ForegroundColor Red
        Write-Host "   Please install kubectl first" -ForegroundColor Yellow
        exit 1
    }
    
    # Check if Helm is available
    $helmAvailable = $false
    if (Get-Command helm -ErrorAction SilentlyContinue) {
        $helmAvailable = $true
    } else {
        Write-Host "❌ Helm is required but not found" -ForegroundColor Red
        Write-Host "   Please install Helm: choco install kubernetes-helm" -ForegroundColor Yellow
        exit 1
    }
    
    Write-Host "🚀 Deploying Milvus to Kubernetes..." -ForegroundColor Yellow
    & "$PSScriptRoot\deploy.ps1" standalone
    
    Write-Host ""
    Write-Host "⚠️  IMPORTANT: You need to run port-forwarding in a separate terminal:" -ForegroundColor Yellow
    Write-Host "   kubectl port-forward -n milvus svc/milvus 19530:19530" -ForegroundColor White
}
else {
    Write-Host "❌ Invalid choice" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Setting up Python environment..." -ForegroundColor Green

# Check if virtual environment exists
if (-not (Test-Path "venv")) {
    Write-Host "📦 Creating virtual environment..." -ForegroundColor Yellow
    python -m venv venv
}

# Activate virtual environment
Write-Host "🔌 Activating virtual environment..." -ForegroundColor Yellow
& "venv\Scripts\Activate.ps1"

# Install dependencies
Write-Host "📥 Installing Python packages..." -ForegroundColor Yellow
pip install --upgrade pip
pip install -r requirements.txt

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Setup Complete!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "1. Test connection: python test_connection.py" -ForegroundColor White
Write-Host "2. Run all tests: python run_all_tests.py" -ForegroundColor White
Write-Host ""
Write-Host "If using Kubernetes, make sure port-forwarding is running!" -ForegroundColor Yellow
