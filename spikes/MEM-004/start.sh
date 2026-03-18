#!/bin/bash
# MEM-004: Prompt Library Versioning & Activation
# Quick Start Script for macOS/Linux

echo ""
echo "╔════════════════════════════════════════════════════════════╗"
echo "║        Memory Spikes - Prompt Versioning System            ║"
echo "║                    Starting...                              ║"
echo "╚════════════════════════════════════════════════════════════╝"
echo ""

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "✗ Docker is not running or not installed"
    echo "Please start Docker or install it"
    echo ""
    exit 1
fi

echo "✓ Docker is running"
echo ""

# Check if docker-compose.yml exists
if [ ! -f "docker-compose.yml" ]; then
    echo "✗ docker-compose.yml not found"
    echo "Make sure you're in the project directory"
    echo ""
    exit 1
fi

echo "ℹ Starting services with docker-compose..."
echo ""

docker-compose up

echo ""
echo "╔════════════════════════════════════════════════════════════╗"
echo "║            Services Stopped                                ║"
echo "║                                                              ║"
echo "║  To restart: Run this script again                          ║"
echo "║  To stop: Press Ctrl+C                                     ║"
echo "║  To cleanup: docker-compose down -v                        ║"
echo "╚════════════════════════════════════════════════════════════╝"
echo ""
