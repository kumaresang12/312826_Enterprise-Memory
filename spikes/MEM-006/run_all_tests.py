import subprocess
import sys
import os
import json
from pathlib import Path
from datetime import datetime


def run_command(cmd, description):
    print(f"\n{'='*80}")
    print(f"▶ {description}")
    print(f"{'='*80}")
    
    try:
        result = subprocess.run(cmd, shell=True, capture_output=False, text=True)
        if result.returncode == 0:
            print(f"✓ {description} - PASSED")
            return True
        else:
            print(f"✗ {description} - FAILED (exit code: {result.returncode})")
            return False
    except Exception as e:
        print(f"✗ {description} - ERROR: {e}")
        return False


def check_dependencies():
    print("\n" + "="*80)
    print("CHECKING DEPENDENCIES")
    print("="*80)
    
    required_packages = ['numpy', 'pytest', 'matplotlib']
    missing = []
    
    for package in required_packages:
        try:
            __import__(package)
            print(f"✓ {package:15} - Available")
        except ImportError:
            print(f"✗ {package:15} - MISSING")
            missing.append(package)
    
    if missing:
        print(f"\n⚠ Installing missing packages: {', '.join(missing)}")
        cmd = f"pip install {' '.join(missing)} -q"
        os.system(cmd)
        return False
    
    return True


def run_full_test_suite():
    print("\n\n")
    print("█" * 80)
    print("  MEM-006: Complete Test Suite Execution")
    print("█" * 80)
    
    results = {
        'timestamp': datetime.now().isoformat(),
        'tests_run': [],
        'overall_status': 'PASS',
    }
    
    print("\n  Checking dependencies...")
    if not check_dependencies():
        print("⚠ Some dependencies were installed. Continuing...")
    
    print("\n  Running main spike...")
    success_main = run_command(
        'python main.py',
        'Main spike with benchmarks'
    )
    results['tests_run'].append({
        'name': 'main.py',
        'status': 'PASS' if success_main else 'FAIL'
    })
    
    print("\n  Generating visualizations...")
    success_viz = run_command(
        'python visualizations.py',
        'Chart generation (7 PNG files)'
    )
    results['tests_run'].append({
        'name': 'visualizations.py',
        'status': 'PASS' if success_viz else 'FAIL'
    })
    
    print("\n  Running pytest suite...")
    success_pytest = run_command(
        'pytest test_mem006.py -v --tb=short',
        'Pytest test suite'
    )
    results['tests_run'].append({
        'name': 'pytest',
        'status': 'PASS' if success_pytest else 'FAIL'
    })
    
    print("\n  Generating coverage report...")
    success_coverage = run_command(
        'pytest test_mem006.py --cov=main --cov-report=html -q',
        'Code coverage report'
    )
    results['tests_run'].append({
        'name': 'coverage',
        'status': 'PASS' if success_coverage else 'FAIL'
    })
    
    if not all(t['status'] == 'PASS' for t in results['tests_run']):
        results['overall_status'] = 'FAIL'

    print_summary(results)
    
    return results['overall_status'] == 'PASS'


def print_summary(results):
    """Print final summary"""
    
    print("\n\n")
    print("█" * 80)
    print("  TEST EXECUTION SUMMARY")
    print("█" * 80)
    
    print(f"\nTimestamp: {results['timestamp']}\n")
    
    print("Test Results:")
    print("-" * 80)
    for test in results['tests_run']:
        status_icon = "✓" if test['status'] == 'PASS' else "✗"
        print(f"  {status_icon} {test['name']:30} {test['status']:10}")
    
    print("-" * 80)
    print(f"\nOverall Status: {results['overall_status']}")
    
    if results['overall_status'] == 'PASS':
        print("\n ALL TESTS PASSED!")
    else:
        print("\n⚠ SOME TESTS FAILED - Review output above")
    
    print("\n" + "="*80)
    print("ARTIFACTS GENERATED")
    print("="*80)
    
    artifacts = {
        'Core': [
            ('main.py', 'Core implementation'),
            ('audit.log', 'Denial audit logs'),
        ],
        'Visualizations': [
            ('01_overhead_analysis.png', 'Latency & overhead'),
            ('02_acl_model_coverage.png', 'Model dimensions'),
            ('03_pre_post_filter_comparison.png', 'Trade-off analysis'),
            ('04_denial_analysis.png', 'Denial patterns'),
            ('05_scalability_analysis.png', 'Cost & feasibility'),
            ('06_user_access_patterns.png', 'Access matrices'),
            ('07_performance_dashboard.png', 'Complete summary'),
        ],
        'Reports': [
            ('htmlcov/index.html', 'Coverage report'),
        ],
    }
    
    for category, files in artifacts.items():
        print(f"\n{category}:")
        for filename, description in files:
            if Path(filename).exists():
                size = Path(filename).stat().st_size
                size_str = f"{size/1024:.1f}KB" if size > 1024 else f"{size}B"
                print(f"  ✓ {filename:40} ({size_str:>8}) - {description}")
            else:
                print(f"  · {filename:40} (optional) - {description}")
    
    print("="*80 + "\n")


def main():
    """Main entry point"""
    
    os.chdir(Path(__file__).parent)
    
    success = run_full_test_suite()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
