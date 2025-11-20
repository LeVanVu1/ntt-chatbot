"""
Pinecone Manager - Simple version WITHOUT langchain dependency
Chỉ dùng Pinecone SDK + SentenceTransformers
"""

import os
from pinecone import Pinecone
from sentence_transformers import SentenceTransformer

class SimplePineconeManager:
    def __init__(self, api_key, index_name, model_name='paraphrase-multilingual-MiniLM-L12-v2'):
        self.api_key = api_key
        self.index_name = index_name
        self.pc = None
        self.index = None
        self.model = None
        self.model_name = model_name
        
        self._initialize()
    
    def _initialize(self):
        """Khởi tạo Pinecone và SentenceTransformer"""
        try:
            # Initialize Pinecone
            self.pc = Pinecone(api_key=self.api_key)
            
            # Connect to index
            self.index = self.pc.Index(self.index_name)
            
            # Load embedding model
            print(f"Loading embedding model: {self.model_name}...")
            self.model = SentenceTransformer(self.model_name)
            
            print("✅ SimplePineconeManager initialized successfully")
            return True
        except Exception as e:
            print(f"❌ Error initializing SimplePineconeManager: {str(e)}")
            return False
    
    def search(self, query, top_k=5, metadata_filter=None):
        """
        Search Pinecone với query text
        
        Args:
            query (str): Query text
            top_k (int): Số lượng kết quả trả về
            metadata_filter (dict): Pinecone metadata filter
        
        Returns:
            list: List of matches với score và metadata
        """
        try:
            # Encode query
            query_embedding = self.model.encode(query, convert_to_numpy=True).tolist()
            
            # Search Pinecone
            results = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=metadata_filter
            )
            
            return results.matches
        except Exception as e:
            print(f"❌ Search error: {str(e)}")
            return []
    
    def get_stats(self):
        """Lấy thống kê index"""
        try:
            return self.index.describe_index_stats()
        except Exception as e:
            print(f"❌ Error getting stats: {str(e)}")
            return None


def initialize_simple_pinecone(api_key, index_name, debug_logs=None):
    """
    Khởi tạo SimplePineconeManager
    
    Args:
        api_key (str): Pinecone API key
        index_name (str): Pinecone index name
        debug_logs (list): Debug logs list để append
    
    Returns:
        SimplePineconeManager hoặc None nếu lỗi
    """
    if not api_key:
        if debug_logs:
            debug_logs.append("❌ Không có Pinecone API key")
        return None
    
    try:
        if debug_logs:
            debug_logs.append(f"Khởi tạo SimplePineconeManager với index '{index_name}'...")
        
        manager = SimplePineconeManager(api_key, index_name)
        
        # Test connection
        stats = manager.get_stats()
        if stats:
            if debug_logs:
                debug_logs.append(f"✅ Pinecone connected: {stats.total_vector_count} vectors")
            return manager
        else:
            if debug_logs:
                debug_logs.append("❌ Không thể kết nối Pinecone")
            return None
            
    except Exception as e:
        if debug_logs:
            debug_logs.append(f"❌ Lỗi khởi tạo Pinecone: {str(e)}")
        return None


def search_simple_pinecone(manager, query, top_k=5, metadata_filter=None, debug_logs=None):
    """
    Tìm kiếm trong Pinecone và format kết quả
    
    Args:
        manager: SimplePineconeManager instance
        query (str): Query text
        top_k (int): Số kết quả
        metadata_filter (dict): Metadata filter
        debug_logs (list): Debug logs
    
    Returns:
        str: Formatted search results
    """
    if not manager:
        return "Không tìm thấy thông tin liên quan trong tài liệu"
    
    try:
        matches = manager.search(query, top_k=top_k, metadata_filter=metadata_filter)
        
        if not matches:
            if debug_logs:
                debug_logs.append("⚠️ Pinecone không trả về kết quả")
            return "Không tìm thấy thông tin liên quan trong tài liệu"
        
        # Format results
        results = []
        for i, match in enumerate(matches, 1):
            score = match.score
            metadata = match.metadata
            
            text = metadata.get('text', '')
            summary = metadata.get('summary', '')
            tags = metadata.get('tags', '')
            
            result_text = f"=== Kết quả {i} (Độ tương đồng: {score:.3f}) ===\n"
            if summary:
                result_text += f"**{summary}**\n\n"
            result_text += f"{text}\n"
            if tags:
                result_text += f"Tags: {tags}\n"
            
            results.append(result_text)
        
        if debug_logs:
            debug_logs.append(f"✅ Tìm thấy {len(matches)} kết quả từ Pinecone (top score: {matches[0].score:.3f})")
        
        return "\n".join(results)
        
    except Exception as e:
        if debug_logs:
            debug_logs.append(f"❌ Lỗi search Pinecone: {str(e)}")
        return "Không tìm thấy thông tin liên quan trong tài liệu"
