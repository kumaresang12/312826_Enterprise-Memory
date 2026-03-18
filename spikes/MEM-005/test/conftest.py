"""
Pytest configuration for cache tests
"""
import os
from pathlib import Path


def pytest_configure(config):
    """Create results directory before tests run"""
    results_dir = Path(__file__).parent.parent / "results"
    results_dir.mkdir(exist_ok=True)
