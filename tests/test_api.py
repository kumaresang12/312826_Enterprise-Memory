"""
Test script for Enterprise Memory ETL System
"""

import requests
import json
import time
import os

# Configuration
BASE_URL = "http://localhost:8000"
TENANT_ID = "tenant-001"
REGION = "us-east-1"
CLASSIFICATION_CONTEXT = "general"
TRACE_ID = "test-trace-001"

def test_health_check():
    """Test health check endpoint"""
    print("Testing health check endpoint...")
    response = requests.get(f"{BASE_URL}/")
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    assert response.status_code == 200
    print("✓ Health check passed\n")

def test_create_ingestion():
    """Test creating an ingestion request"""
    print("Testing create ingestion endpoint...")
    
    # Create a sample text file
    sample_content = """
This is a sample document for testing the Enterprise Memory ETL system.

Chapter 1: Introduction
This chapter introduces the main concepts of the system. The Enterprise Memory system 
is designed to process documents and extract meaningful information.

Chapter 2: Architecture
The system uses a multi-tenant architecture with PostgreSQL for storage. Each tenant 
can have their own configuration and settings.

Chapter 3: Processing Pipeline
Documents are processed through several stages: extraction, chunking, embedding 
generation, and topic modeling. The system uses LiteLLM for generating embeddings.

Chapter 4: Vector Storage
Embeddings are stored in a vector database for efficient similarity search. The 
system supports both PostgreSQL and Milvus as vector stores.

Chapter 5: Conclusion
This document demonstrates the capabilities of the Enterprise Memory ETL system. 
The system is designed for production use with robust error handling and monitoring.
"""
    
    # Save to a temporary file
    test_file = "test_document.txt"
    with open(test_file, "w") as f:
        f.write(sample_content)
    
    try:
        # Prepare headers
        headers = {
            "tenant_id": TENANT_ID,
            "region": REGION,
            "classification_context": CLASSIFICATION_CONTEXT,
            "trace_id": TRACE_ID
        }
        
        # Prepare file
        with open(test_file, "rb") as f:
            files = {"file": (test_file, f, "text/plain")}
            
            # Make request
            response = requests.post(
                f"{BASE_URL}/v1/ingestions",
                headers=headers,
                files=files
            )
        
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 200:
            print("✓ Ingestion created successfully\n")
            return response.json()["ingestion_id"]
        else:
            print("✗ Ingestion creation failed\n")
            return None
            
    finally:
        # Clean up
        if os.path.exists(test_file):
            os.remove(test_file)

def test_get_ingestion_status(ingestion_id):
    """Test getting ingestion status"""
    print(f"Testing get ingestion status endpoint for ID: {ingestion_id}...")
    
    headers = {
        "tenant_id": TENANT_ID
    }
    
    # Poll for status
    max_attempts = 30
    for attempt in range(max_attempts):
        response = requests.get(
            f"{BASE_URL}/v1/ingestions/{ingestion_id}",
            headers=headers
        )
        
        print(f"Attempt {attempt + 1}/{max_attempts}")
        print(f"Status Code: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"Ingestion Status: {data['status']}")
            print(f"Response: {json.dumps(data, indent=2)}")
            
            if data["status"] in ["COMPLETED", "FAILED"]:
                if data["status"] == "COMPLETED":
                    print(f"✓ Ingestion completed successfully")
                    print(f"  Total Chunks: {data.get('total_chunks', 'N/A')}")
                    print(f"  Total Topics: {data.get('total_topics', 'N/A')}")
                else:
                    print(f"✗ Ingestion failed: {data.get('error_message', 'Unknown error')}")
                break
        else:
            print(f"✗ Failed to get status: {response.text}")
            break
        
        # Wait before next attempt
        time.sleep(2)
    
    print()

def main():
    """Main test function"""
    print("=" * 60)
    print("Enterprise Memory ETL System - Test Suite")
    print("=" * 60)
    print()
    
    try:
        # Test 1: Health check
        test_health_check()
        
        # Test 2: Create ingestion
        ingestion_id = test_create_ingestion()
        
        if ingestion_id:
            # Test 3: Get ingestion status
            test_get_ingestion_status(ingestion_id)
        
        print("=" * 60)
        print("Test suite completed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n✗ Test failed with error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
