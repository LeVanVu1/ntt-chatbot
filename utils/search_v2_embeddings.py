"""
FIXED: find_relevant_chunks với vector search (embeddings)
So sánh với phiên bản cũ (keyword matching)
"""

import json
import numpy as np
from typing import List, Dict, Tuple, Optional

def load_knowledge_base_chunks(file_path: str = "documents/nttu-knowledge-base-full.json") -> List[Dict]:
    """Load knowledge base chunks from JSON file"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ Error loading knowledge base: {e}")
        return []

def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors"""
    vec1 = np.array(vec1)
    vec2 = np.array(vec2)
    
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    return dot_product / (norm1 * norm2)

def get_query_embedding(query: str, api_key: str, model: str = "text-embedding-3-small") -> Optional[List[float]]:
    """Get embedding for query using OpenAI API"""
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        
        response = client.embeddings.create(
            input=query,
            model=model
        )
        return response.data[0].embedding
    except Exception as e:
        print(f"❌ Error getting query embedding: {e}")
        return None

def find_relevant_chunks_with_embeddings(
    query: str,
    api_key: str,
    top_k: int = 5,
    min_score: float = 0.5,
    knowledge_base_file: str = "documents/nttu-knowledge-base-full.json",
    debug: Optional[List[str]] = None
) -> str:
    """
    Find relevant chunks using vector search (embeddings)
    
    Args:
        query: User query
        api_key: OpenAI API key for query embedding
        top_k: Number of top chunks to return
        min_score: Minimum similarity score (0-1)
        knowledge_base_file: Path to knowledge base JSON
        debug: Debug log list
    
    Returns:
        Formatted string with relevant chunks
    """
    if debug:
        debug.append(f"🔍 Vector search: query='{query}', top_k={top_k}, min_score={min_score}")
    
    # Load knowledge base
    chunks = load_knowledge_base_chunks(knowledge_base_file)
    if not chunks:
        if debug:
            debug.append("❌ No chunks loaded from knowledge base")
        return "Không có dữ liệu để tìm kiếm."
    
    if debug:
        debug.append(f"✅ Loaded {len(chunks)} chunks")
    
    # Check embeddings
    chunks_with_embeddings = [c for c in chunks if c.get('embedding')]
    if not chunks_with_embeddings:
        if debug:
            debug.append("⚠️ No chunks have embeddings! Using fallback keyword search")
        return find_relevant_chunks_keyword_fallback(query, chunks, top_k, debug)
    
    if debug:
        debug.append(f"✅ {len(chunks_with_embeddings)}/{len(chunks)} chunks have embeddings")
    
    # Get query embedding
    query_embedding = get_query_embedding(query, api_key)
    if not query_embedding:
        if debug:
            debug.append("⚠️ Failed to get query embedding! Using fallback")
        return find_relevant_chunks_keyword_fallback(query, chunks, top_k, debug)
    
    if debug:
        debug.append(f"✅ Query embedding: {len(query_embedding)} dimensions")
    
    # Calculate similarities
    scored_chunks: List[Tuple[Dict, float]] = []
    for chunk in chunks_with_embeddings:
        similarity = cosine_similarity(query_embedding, chunk['embedding'])
        scored_chunks.append((chunk, similarity))
    
    # Sort by score
    scored_chunks.sort(key=lambda x: x[1], reverse=True)
    
    if debug:
        debug.append(f"📊 Top 10 scores: {[f'{s:.3f}' for _, s in scored_chunks[:10]]}")
    
    # Filter by min_score and take top_k
    relevant_chunks = [(c, s) for c, s in scored_chunks if s >= min_score][:top_k]
    
    if not relevant_chunks:
        if debug:
            debug.append(f"⚠️ No chunks above min_score={min_score}. Using top {top_k} anyway")
        relevant_chunks = scored_chunks[:top_k]
    
    # Format result
    result_parts = []
    for i, (chunk, score) in enumerate(relevant_chunks, 1):
        # Use summary if available, else text_with_context, else text
        content = chunk.get('summary') or chunk.get('text_with_context') or chunk.get('text', '')
        section = chunk.get('section', 'Unknown')
        chunk_id = chunk.get('id', f'chunk_{i}')
        
        result_parts.append(
            f"[Đoạn {i} - Similarity: {score:.3f} - {section}]\n{content}"
        )
    
    result = '\n\n'.join(result_parts)
    
    if debug:
        debug.append(f"✅ Returned {len(relevant_chunks)} chunks ({len(result)} chars)")
    
    return result

def find_relevant_chunks_keyword_fallback(
    query: str,
    chunks: List[Dict],
    top_k: int = 5,
    debug: Optional[List[str]] = None
) -> str:
    """
    Fallback to keyword matching when embeddings not available
    """
    if debug:
        debug.append("🔄 Using keyword fallback search")
    
    # Extract keywords from query
    keywords = query.lower().split()
    
    # Score chunks based on keyword matches
    scored_chunks: List[Tuple[Dict, int]] = []
    for chunk in chunks:
        text = (chunk.get('text') or '').lower()
        tags = [t.lower() for t in chunk.get('tags', [])]
        
        # Count keyword matches
        score = 0
        for keyword in keywords:
            if keyword in text:
                score += text.count(keyword) * 2  # Text matches worth more
            if keyword in ' '.join(tags):
                score += 1  # Tag matches
        
        if score > 0:
            scored_chunks.append((chunk, score))
    
    # Sort by score
    scored_chunks.sort(key=lambda x: x[1], reverse=True)
    
    # Take top_k
    top_chunks = scored_chunks[:top_k]
    
    if not top_chunks:
        if debug:
            debug.append("❌ No keyword matches found")
        return "Không tìm thấy thông tin liên quan."
    
    # Format result
    result_parts = []
    for i, (chunk, score) in enumerate(top_chunks, 1):
        content = chunk.get('summary') or chunk.get('text_with_context') or chunk.get('text', '')
        section = chunk.get('section', 'Unknown')
        
        result_parts.append(
            f"[Đoạn {i} - Keyword score: {score} - {section}]\n{content}"
        )
    
    result = '\n\n'.join(result_parts)
    
    if debug:
        debug.append(f"✅ Keyword search: {len(top_chunks)} chunks")
    
    return result

# Example usage
if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    
    if not api_key:
        print("❌ No OPENAI_API_KEY found! Testing keyword fallback only")
        
        # Test keyword fallback
        debug_logs = []
        query = "Ngành Y khoa học phí bao nhiêu?"
        result = find_relevant_chunks_keyword_fallback(
            query,
            load_knowledge_base_chunks(),
            top_k=3,
            debug=debug_logs
        )
        
        print("\n".join(debug_logs))
        print("\nResult:")
        print(result)
    else:
        # Test vector search
        debug_logs = []
        query = "Ngành Y khoa học phí bao nhiêu?"
        result = find_relevant_chunks_with_embeddings(
            query,
            api_key=api_key,
            top_k=3,
            min_score=0.5,
            debug=debug_logs
        )
        
        print("\n".join(debug_logs))
        print("\nResult:")
        print(result)
