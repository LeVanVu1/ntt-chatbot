"""
Pinecone Microservice Client
Gọi Pinecone service (port 8502) từ main Flask app
"""

import requests
import os

PINECONE_SERVICE_URL = os.getenv('PINECONE_SERVICE_URL', 'http://localhost:8502')
PINECONE_SERVICE_TIMEOUT = int(os.getenv('PINECONE_SERVICE_TIMEOUT', '10'))


def check_pinecone_health():
    """
    Kiểm tra xem Pinecone service có sẵn sàng không
    
    Returns:
        bool: True nếu service healthy, False nếu không
    """
    try:
        response = requests.get(
            f'{PINECONE_SERVICE_URL}/healthz',
            timeout=2
        )
        
        if response.status_code == 200:
            data = response.json()
            return data.get('status') == 'healthy'
        return False
        
    except Exception as e:
        print(f"⚠️ Pinecone service health check failed: {str(e)}")
        return False


def search_with_pinecone_service(query, top_k=20, metadata_filter=None, timeout=None):
    """
    Gọi Pinecone microservice để search vector
    
    Args:
        query (str): Câu hỏi cần tìm kiếm
        top_k (int): Số lượng kết quả trả về (default: 20)
        metadata_filter (dict): Bộ lọc metadata (optional)
        timeout (int): Timeout in seconds (default: PINECONE_SERVICE_TIMEOUT)
    
    Returns:
        str: Formatted search results hoặc None nếu lỗi
    """
    if timeout is None:
        timeout = PINECONE_SERVICE_TIMEOUT
        
    try:
        payload = {
            'query': query,
            'top_k': top_k
        }
        
        if metadata_filter:
            payload['metadata_filter'] = metadata_filter
        
        response = requests.post(
            f'{PINECONE_SERVICE_URL}/search',
            json=payload,
            timeout=timeout
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get('success'):
                return data.get('results')
        
        # Log error nếu có
        print(f"⚠️ Pinecone service returned status {response.status_code}")
        if response.status_code != 200:
            print(f"   Response: {response.text[:200]}")
        
        return None
        
    except requests.exceptions.Timeout:
        print(f"⚠️ Pinecone service timeout after {timeout}s")
        return None
        
    except requests.exceptions.ConnectionError:
        print(f"⚠️ Cannot connect to Pinecone service at {PINECONE_SERVICE_URL}")
        return None
        
    except Exception as e:
        print(f"⚠️ Pinecone service error: {str(e)}")
        return None


def get_pinecone_stats():
    """
    Lấy thống kê từ Pinecone service
    
    Returns:
        dict: Stats data hoặc None nếu lỗi
    """
    try:
        response = requests.get(
            f'{PINECONE_SERVICE_URL}/stats',
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get('success'):
                return data.get('stats')
        return None
        
    except Exception as e:
        print(f"⚠️ Failed to get Pinecone stats: {str(e)}")
        return None
