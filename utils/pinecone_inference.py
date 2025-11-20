"""
Pinecone Inference API Integration
- Sử dụng Pinecone cloud embedding (KHÔNG CẦN torch/sentence-transformers)
- Tích hợp trực tiếp vào main app (KHÔNG CẦN microservice riêng)
- Khởi động nhanh (<2s)
- Accuracy cao hơn (multilingual-e5-large > MiniLM-L12-v2)
"""

import os
from pinecone import Pinecone
from dotenv import load_dotenv

load_dotenv()

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "test")

# Global variables
_pc = None
_index = None
_initialized = False

def initialize_pinecone_inference():
    """
    Khởi tạo Pinecone với Inference API
    - KHÔNG CẦN torch/transformers
    - Khởi động nhanh <2s
    """
    global _pc, _index, _initialized
    
    if _initialized:
        return True
    
    try:
        print("🔌 Initializing Pinecone Inference API...")
        
        # Kết nối Pinecone (không load model)
        _pc = Pinecone(api_key=PINECONE_API_KEY)
        _index = _pc.Index(PINECONE_INDEX_NAME)
        
        # Verify connection
        stats = _index.describe_index_stats()
        total_vectors = stats.total_vector_count
        
        print(f"✅ Pinecone connected: {total_vectors} vectors")
        _initialized = True
        return True
        
    except Exception as e:
        print(f"❌ Pinecone initialization failed: {e}")
        _initialized = False
        return False

def search_with_inference_api(query, top_k=20, metadata_filter=None, timeout=10):
    """
    Tìm kiếm với Pinecone Inference API
    - Embedding qua cloud (không cần torch local)
    - Model: multilingual-e5-large (tốt hơn MiniLM-L12-v2)
    
    Args:
        query (str): Câu hỏi
        top_k (int): Số kết quả tối đa
        metadata_filter (dict): Filter theo metadata
        timeout (int): Timeout (giây)
    
    Returns:
        str: Kết quả formatted hoặc thông báo lỗi
    """
    global _pc, _index, _initialized
    
    if not _initialized:
        if not initialize_pinecone_inference():
            return "Không tìm thấy thông tin liên quan trong tài liệu"
    
    try:
        # ===== PHẦN NÀY LÀ CLOUD EMBEDDING (KHÔNG CẦN TORCH) =====
        # Encode query via Pinecone cloud
        embeddings = _pc.inference.embed(
            model="multilingual-e5-large",  # Model tốt hơn MiniLM
            inputs=[query],
            parameters={"input_type": "query"}
        )
        
        query_embedding = embeddings[0].values
        
        # Search in Pinecone
        results = _index.query(
            vector=query_embedding,
            top_k=top_k,
            include_metadata=True,
            filter=metadata_filter
        )
        
        if not results.matches:
            return "Không tìm thấy thông tin liên quan trong tài liệu"
        
        # Format results
        formatted_results = []
        for i, match in enumerate(results.matches, 1):
            score = match.score
            metadata = match.metadata
            
            text = metadata.get('text', '')
            summary = metadata.get('summary', '')
            source = metadata.get('source', 'unknown')
            
            result_text = f"=== Kết quả {i} (Độ tương đồng: {score:.3f}) ===\n"
            
            if summary:
                result_text += f"{summary}\n\n"
            
            result_text += f"Chi tiết: {text[:500]}\n"
            result_text += f"Nguồn: {source}\n"
            
            formatted_results.append(result_text)
        
        return "\n\n".join(formatted_results[:5])  # Top 5 results
        
    except Exception as e:
        print(f"❌ Pinecone search error: {e}")
        return "Không tìm thấy thông tin liên quan trong tài liệu"

def get_pinecone_stats_inference():
    """
    Lấy thống kê index (không cần microservice)
    
    Returns:
        dict: Thống kê index
    """
    global _index, _initialized
    
    if not _initialized:
        if not initialize_pinecone_inference():
            return None
    
    try:
        stats = _index.describe_index_stats()
        return {
            'total_vectors': stats.total_vector_count,
            'dimension': stats.dimension,
            'index_name': PINECONE_INDEX_NAME
        }
    except Exception as e:
        print(f"❌ Get stats error: {e}")
        return None

def check_pinecone_health_inference():
    """
    Kiểm tra Pinecone có hoạt động không
    
    Returns:
        bool: True nếu OK
    """
    global _initialized
    
    if not _initialized:
        return initialize_pinecone_inference()
    
    try:
        stats = get_pinecone_stats_inference()
        return stats is not None and stats.get('total_vectors', 0) > 0
    except:
        return False
