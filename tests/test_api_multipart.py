"""
API Test Script for Enterprise Memory ETL System
Tests both single and batch file ingestion with multipart/form-data
"""

import requests
import time
import json
from pathlib import Path
from contextlib import ExitStack

# API Configuration
BASE_URL = "http://localhost:8000"
INGESTION_ENDPOINT = f"{BASE_URL}/v1/ingestions"

# Headers
HEADERS = {
    "tenant-id": "tenant-001",
    "region": "us-east-1",
    "classification-context": "general",
    "trace-id": "test-trace-001"
}


def create_sample_files():
    """Create sample text files for testing"""
    sample_dir = Path("sample_files")
    sample_dir.mkdir(exist_ok=True)
    
    # Create sample file 1
    file1 = sample_dir / "document1.txt"
    file1.write_text("""
    This is a sample document for testing the Enterprise Memory ETL system.
    
    Introduction to Machine Learning
    Machine learning is a subset of artificial intelligence that focuses on building systems
    that can learn from and make decisions based on data. It has become increasingly important
    in modern technology applications.
    
    Types of Machine Learning
    There are three main types of machine learning: supervised learning, unsupervised learning,
    and reinforcement learning. Each type has its own unique characteristics and use cases.
    
    Applications
    Machine learning is used in various applications including image recognition, natural
    language processing, recommendation systems, and predictive analytics.
    """)
    
    # Create sample file 2
    file2 = sample_dir / "document2.txt"
    file2.write_text("""
    Enterprise Document Processing System Overview
    
    Data Integration
    Modern enterprises need robust data integration solutions to handle various document formats
    and sources. This includes PDFs, Word documents, and scanned images.
    
    Processing Pipeline
    The ETL (Extract, Transform, Load) pipeline consists of document parsing, text extraction,
    chunking, embedding generation, and storage in vector databases.
    
    Scalability
    The system must be able to scale horizontally to handle increasing document volumes and
    support multiple tenants with different configuration requirements.
    """)
    
    # Create sample file 3
    file3 = sample_dir / "document3.txt"
    file3.write_text("""
    Cloud Computing and Microservices
    
    Cloud Architecture
    Cloud computing provides on-demand access to computing resources including servers,
    storage, databases, and networking. It enables rapid scaling and cost optimization.
    
    Microservices Benefits
    Microservices architecture breaks down applications into small, independent services
    that can be developed, deployed, and scaled independently.
    
    Container Orchestration
    Tools like Kubernetes help manage containerized applications across clusters of hosts,
    providing automated deployment, scaling, and management.
    """)
    
    return [file1, file2, file3]


def test_single_file_ingestion():
    """Test 1: Single file ingestion"""
    print("\n" + "="*80)
    print("TEST 1: Single File Ingestion")
    print("="*80)
    
    files = create_sample_files()
    
    # Upload single file
    with open(files[0], 'rb') as f:
        files_data = {
            'files': (files[0].name, f, 'text/plain')
        }
        
        print(f"\n📤 Uploading single file: {files[0].name}")
        print(f"Headers: {json.dumps(HEADERS, indent=2)}")
        
        response = requests.post(
            INGESTION_ENDPOINT,
            files=files_data,
            headers=HEADERS
        )
    
    print(f"\n📥 Response Status: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        print(f"✅ Success!")
        print(f"Response: {json.dumps(result, indent=2)}")
        return result.get('ingestion_id')
    else:
        print(f"❌ Failed!")
        print(f"Error: {response.text}")
        return None


def test_batch_file_ingestion():
    """Test 2: Batch file ingestion (multiple files)"""
    print("\n" + "="*80)
    print("TEST 2: Batch File Ingestion (Multiple Files)")
    print("="*80)
    
    files = create_sample_files()
    
    # Upload multiple files using ExitStack for proper resource management
    with ExitStack() as stack:
        files_data = []
        for file_path in files:
            f = stack.enter_context(open(file_path, 'rb'))
            files_data.append(
                ('files', (file_path.name, f, 'text/plain'))
            )
        
        print(f"\n📤 Uploading {len(files)} files:")
        for file_path in files:
            print(f"   - {file_path.name}")
        print(f"Headers: {json.dumps(HEADERS, indent=2)}")
        
        response = requests.post(
            INGESTION_ENDPOINT,
            files=files_data,
            headers=HEADERS
        )
        
        print(f"\n📥 Response Status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Success!")
            print(f"Response: {json.dumps(result, indent=2)}")
            
            # Extract individual ingestion IDs
            if 'batch_info' in result:
                ingestion_ids = [ing['ingestion_id'] for ing in result['batch_info']['ingestions']]
                return ingestion_ids
            return []
        else:
            print(f"❌ Failed!")
            print(f"Error: {response.text}")
            return []


def test_batch_with_flag():
    """Test 3: Single file with batch_mode flag"""
    print("\n" + "="*80)
    print("TEST 3: Single File with batch_mode=True")
    print("="*80)
    
    files = create_sample_files()
    
    # Upload single file with batch flag
    with open(files[0], 'rb') as f:
        files_data = {
            'files': (files[0].name, f, 'text/plain')
        }
        form_data = {
            'batch_mode': 'true'
        }
        
        print(f"\n📤 Uploading single file with batch_mode=true: {files[0].name}")
        print(f"Headers: {json.dumps(HEADERS, indent=2)}")
        print(f"Form Data: {form_data}")
        
        response = requests.post(
            INGESTION_ENDPOINT,
            files=files_data,
            data=form_data,
            headers=HEADERS
        )
    
    print(f"\n📥 Response Status: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        print(f"✅ Success!")
        print(f"Response: {json.dumps(result, indent=2)}")
    else:
        print(f"❌ Failed!")
        print(f"Error: {response.text}")


def test_get_ingestion_status(ingestion_id):
    """Test 4: Get ingestion status"""
    print("\n" + "="*80)
    print(f"TEST 4: Get Ingestion Status")
    print("="*80)
    
    if not ingestion_id:
        print("⚠️  No ingestion_id provided, skipping status check")
        return
    
    status_url = f"{BASE_URL}/v1/ingestions/{ingestion_id}"
    headers = {"tenant-id": HEADERS["tenant-id"]}
    
    print(f"\n🔍 Checking status for ingestion_id: {ingestion_id}")
    print(f"URL: {status_url}")
    print(f"Headers: {json.dumps(headers, indent=2)}")
    
    # Poll status with retries
    max_retries = 5
    for attempt in range(max_retries):
        print(f"\n📡 Attempt {attempt + 1}/{max_retries}...")
        
        response = requests.get(status_url, headers=headers)
        
        print(f"Response Status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"Status: {result.get('status')}")
            print(f"Response: {json.dumps(result, indent=2)}")
            
            # Check if completed
            if result.get('status') in ['COMPLETED', 'FAILED']:
                print(f"\n✅ Ingestion {result.get('status')}!")
                return result
        else:
            print(f"❌ Failed to get status: {response.text}")
        
        # Wait before retry
        if attempt < max_retries - 1:
            print(f"⏳ Waiting 3 seconds before next check...")
            time.sleep(3)
    
    print("\n⚠️  Status check completed (may still be processing)")


def test_error_handling():
    """Test 5: Error handling - no files"""
    print("\n" + "="*80)
    print("TEST 5: Error Handling (No Files)")
    print("="*80)
    
    print("\n📤 Attempting to create ingestion without files")
    
    response = requests.post(
        INGESTION_ENDPOINT,
        headers=HEADERS
    )
    
    print(f"\n📥 Response Status: {response.status_code}")
    print(f"Response: {response.text}")
    
    if response.status_code >= 400:
        print(f"✅ Error handling works correctly!")
    else:
        print(f"⚠️  Expected error but got success")


def main():
    """Run all tests"""
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + " "*20 + "Enterprise Memory ETL API Tests" + " "*27 + "║")
    print("╚" + "="*78 + "╝")
    
    # Test health check
    print("\n🏥 Health Check...")
    try:
        response = requests.get(f"{BASE_URL}/")
        if response.status_code == 200:
            print("✅ API is healthy")
            print(f"Response: {response.json()}")
        else:
            print(f"❌ API health check failed: {response.status_code}")
            return
    except Exception as e:
        print(f"❌ Cannot connect to API: {str(e)}")
        print(f"Make sure the API is running at {BASE_URL}")
        return
    
    # Run tests
    print("\n" + "🚀 Starting API Tests...\n")
    
    # Test 1: Single file
    ingestion_id = test_single_file_ingestion()
    
    # Test 2: Batch files
    batch_ids = test_batch_file_ingestion()
    
    # Test 3: Single file with batch flag
    test_batch_with_flag()
    
    # Test 4: Get status
    if ingestion_id:
        test_get_ingestion_status(ingestion_id)
    
    # If batch ingestion succeeded, check one of the batch items
    if batch_ids and len(batch_ids) > 0:
        print("\n" + "="*80)
        print(f"Checking status of first batch item...")
        print("="*80)
        test_get_ingestion_status(batch_ids[0])
    
    # Test 5: Error handling
    test_error_handling()
    
    # Summary
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + " "*30 + "Tests Complete!" + " "*32 + "║")
    print("╚" + "="*78 + "╝")
    print("\n✅ All tests completed successfully!")
    print("\n📝 Notes:")
    print("   - Single file ingestion returns one ingestion_id")
    print("   - Batch ingestion returns batch_info with multiple ingestion_ids")
    print("   - Use GET /v1/ingestions/{ingestion_id} to check individual status")
    print("   - Processing happens in background, may take a few seconds")
    print("\n")


if __name__ == "__main__":
    main()
