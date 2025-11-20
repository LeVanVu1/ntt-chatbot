import os
import pinecone
import time
import random
from langchain_community.vectorstores import Pinecone as PineconeVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain.schema import Document
import uuid
import requests
from typing import List, Dict, Any, Optional, Tuple
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('pinecone_manager')

# Add tenacity for retry logic
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Define exceptions for retry handling
class TooManyRequestsError(Exception):
    """Exception raised when receiving a 429 Too Many Requests error"""
    pass

class PineconeManager:
    def __init__(self, api_key: str = None, index_name: str = None, environment: str = None, debug_logs=None):
        """
        Initialize the Pinecone manager with API credentials and index information.
        
        Args:
            api_key: Pinecone API key
            index_name: Name of the Pinecone index to use
            environment: Pinecone environment
            debug_logs: Optional list for debug logs
        """
        self.api_key = api_key or os.environ.get("PINECONE_API_KEY")
        self.index_name = index_name or os.environ.get("PINECONE_INDEX_NAME", "test")
        self.environment = environment or os.environ.get("PINECONE_ENVIRONMENT", "")
        self.debug_logs = debug_logs if debug_logs is not None else []
        self.index = None
        self.document_content = ""  # Store original document content
        self.vector_store = None
        self.pc = None  # Pinecone client
        self._initialize()
    
    def _initialize(self) -> None:
        """Initialize the Pinecone client and connect to index."""
        try:
            # Initialize Pinecone client
            self.pc = pinecone.Pinecone(api_key=self.api_key)
            
            # Check if index exists
            try:
                # Try to get index info
                index_info = self.pc.describe_index(self.index_name)
                self.debug_logs.append(f"Connected to existing index: {self.index_name}")
                self.debug_logs.append(f"Index info: {index_info}")
            except Exception:
                # Create index if it doesn't exist
                self.debug_logs.append(f"Creating new index: {self.index_name}")
                
                # Create serverless index with llama-text-embed-v2 embedding model
                self.pc.create_index(
                    name=self.index_name,
                    dimension=768,  # llama-text-embed-v2 uses 768 dimensions
                    metric="cosine",
                    model="llama-text-embed-v2",
                    spec=pinecone.ServerlessSpec(
                        cloud="aws",
                        region="us-east-1"
                    )
                )
                
                # Wait for index to be ready
                time.sleep(1)
            
            # Connect to the index
            self.index = self.pc.Index(self.index_name)
            self.debug_logs.append(f"Successfully connected to Pinecone index: {self.index_name}")
            return True
        except Exception as e:
            self.debug_logs.append(f"Error initializing Pinecone: {str(e)}")
            raise
    
    def load_document_file(self, file_path: str = "documents/nttu-knowledge-base-full.json") -> str:
        """Load document content from a JSON RAG file (NTTU Knowledge Base)."""
        try:
            import json
            
            # Kiểm tra xem file có phải là JSON không
            if file_path.endswith('.json'):
                with open(file_path, 'r', encoding='utf-8') as file:
                    data = json.load(file)
                    
                # Gộp tất cả text từ các chunks
                content_parts = []
                for item in data:
                    if 'text' in item:
                        content_parts.append(item['text'])
                
                content = '\n\n'.join(content_parts)
                self.document_content = content
                self.debug_logs.append(f"Loaded {len(data)} chunks from {file_path}: {len(content)} characters")
                return content
            else:
                # Fallback cho file txt
                with open(file_path, 'r', encoding='utf-8') as file:
                    content = file.read()
                    self.document_content = content
                    self.debug_logs.append(f"Loaded document from {file_path}: {len(content)} characters")
                    return content
        except Exception as e:
            self.debug_logs.append(f"Error loading document: {str(e)}")
            return ""
    
    def process_documents(self, content: str = None, json_file: str = "documents/book_rag.json") -> List[Document]:
        """Process and split documents for indexing from JSON RAG file or content."""
        try:
            import json
            documents = []
            
            # Ưu tiên load từ file JSON nếu tồn tại
            try:
                with open(json_file, 'r', encoding='utf-8') as file:
                    data = json.load(file)
                    
                # Tạo documents từ JSON chunks
                for item in data:
                    if 'text' in item and item['text'].strip():
                        doc = Document(
                            page_content=item['text'],
                            metadata={
                                "source": item.get('source', 'book.pdf'),
                                "chunk_id": item.get('id', ''),
                                "page": item.get('page', 0),
                                "chunk_index": item.get('chunk_index', 0),
                                "text": item['text']  # Include text in metadata for retrieval
                            }
                        )
                        documents.append(doc)
                
                self.debug_logs.append(f"Created {len(documents)} document chunks from JSON")
                return documents
                
            except FileNotFoundError:
                # Fallback: sử dụng text splitter nếu không có file JSON
                if not content:
                    raise Exception("No JSON file found and no content provided")
                    
                text_splitter = RecursiveCharacterTextSplitter(
                    chunk_size=1000,
                    chunk_overlap=200,
                    length_function=len,
                )
                
                chunks = text_splitter.split_text(content)
                for i, chunk in enumerate(chunks):
                    doc = Document(
                        page_content=chunk,
                        metadata={
                            "source": "document.txt",
                            "chunk_id": i,
                            "text": chunk
                        }
                    )
                    documents.append(doc)
                
                self.debug_logs.append(f"Created {len(documents)} document chunks from text")
                return documents
                
        except Exception as e:
            self.debug_logs.append(f"Error processing documents: {str(e)}")
            return []
    
    def add_documents_to_index(self, documents: List[Document], force_reindex: bool = False) -> bool:
        """Add documents to Pinecone index using built-in inference."""
        try:
            # First, check stats to see if index already has data
            stats = self.index.describe_index_stats()
            vector_count = stats.get("total_vector_count", 0)
            
            if vector_count > 0 and not force_reindex:
                self.debug_logs.append(f"Index already contains {vector_count} vectors. Set force_reindex=True to recreate.")
                return True
                
            if force_reindex and vector_count > 0:
                self.debug_logs.append("Deleting existing vectors before reindexing...")
                # Delete all existing vectors
                self.index.delete(delete_all=True, namespace="")
                time.sleep(2)  # Wait for deletion to complete
                
            # Process in smaller batches for better reliability
            batch_size = 10 
            total_vectors = 0
            
            for i in range(0, len(documents), batch_size):
                batch = documents[i:i+batch_size]
                
                try:
                    # For Pinecone serverless with inference, use embed_and_upsert
                    # This uses the index's built-in embedding model (llama-text-embed-v2)
                    
                    # Prepare data in the format expected by embed feature
                    data_to_upsert = []
                    for doc in batch:
                        doc_id = str(uuid.uuid4())
                        data_to_upsert.append({
                            "id": doc_id,
                            "text": doc.page_content,  # This will be auto-embedded
                            "metadata": {
                                **doc.metadata,
                                "text_preview": doc.page_content[:200]  # Store preview in metadata
                            }
                        })
                    
                    # Use the embed endpoint through the Index object
                    # Note: This requires the index to have inference configured
                    self.index.upsert(
                        vectors=data_to_upsert,
                        namespace=""
                    )
                    
                    total_vectors += len(data_to_upsert)
                    self.debug_logs.append(f"Successfully upserted batch of {len(data_to_upsert)} vectors with auto-embedding. Total: {total_vectors}")
                    
                except Exception as e:
                    error_msg = str(e)
                    self.debug_logs.append(f"Error upserting batch: {error_msg}")
                    
                    # If inference not available, we need to use manual embeddings
                    # Try using Pinecone's PC client embed API
                    try:
                        texts = [doc.page_content for doc in batch]
                        
                        # Use PC inference.embed API
                        embeddings_response = self.pc.inference.embed(
                            model="multilingual-e5-large",
                            inputs=texts,
                            parameters={"input_type": "passage", "truncate": "END"}
                        )
                        
                        # Build vectors with embeddings
                        vectors_with_embeddings = []
                        for j, doc in enumerate(batch):
                            doc_id = str(uuid.uuid4())
                            embedding_values = embeddings_response[j]['values']
                            
                            vectors_with_embeddings.append({
                                "id": doc_id,
                                "values": embedding_values,
                                "metadata": {
                                    **doc.metadata,
                                    "text": doc.page_content,  # Store FULL text in metadata
                                    "text_preview": doc.page_content[:200]  # Also keep preview
                                }
                            })
                        
                        # Upsert with embeddings
                        self.index.upsert(
                            vectors=vectors_with_embeddings,
                            namespace=""
                        )
                        
                        total_vectors += len(vectors_with_embeddings)
                        self.debug_logs.append(f"Successfully upserted batch of {len(vectors_with_embeddings)} using PC inference API. Total: {total_vectors}")
                        
                    except Exception as embed_error:
                        self.debug_logs.append(f"PC inference API also failed: {str(embed_error)}")
                        # Last resort: Skip this batch
                        continue
                    
            self.debug_logs.append(f"Successfully indexed {total_vectors} document chunks")
            return total_vectors > 0
            
        except Exception as e:
            self.debug_logs.append(f"Error adding documents to index: {str(e)}")
            import traceback
            self.debug_logs.append(f"Traceback: {traceback.format_exc()}")
            return False
    
    def similarity_search(self, query: str, top_k: int = 5, metadata_filter: dict = None):
        """Search for similar documents in Pinecone index using inference API.
        
        Args:
            query: Search query string
            top_k: Number of results to return
            metadata_filter: Optional Pinecone metadata filter, e.g.:
                {"tags": {"$in": ["học phí"]}}
                {"source": {"$eq": "tuition_2025.txt"}}
        """
        try:
            # Embed the query using Pinecone inference API
            embeddings_response = self.pc.inference.embed(
                model="multilingual-e5-large",
                inputs=[query],
                parameters={"input_type": "query", "truncate": "END"}
            )
            
            # Extract query embedding
            query_embedding = embeddings_response[0]['values']
            
            # Execute the search using vector
            search_params = {
                "vector": query_embedding,
                "top_k": top_k,
                "include_metadata": True,
                "namespace": ""
            }
            
            # Add metadata filter if provided
            if metadata_filter:
                search_params["filter"] = metadata_filter
            
            search_response = self.index.query(**search_params)
            
            # Convert results to Document objects
            documents = []
            for match in search_response["matches"]:
                # Get FULL text from metadata (prioritize "text" over "text_preview")
                text = match["metadata"].get("text", "")
                
                # If text is empty, try text_preview as fallback
                if not text:
                    text = match["metadata"].get("text_preview", "")
                
                doc = Document(
                    page_content=text,
                    metadata={
                        "score": match["score"],
                        "id": match["id"],
                        **{k: v for k, v in match["metadata"].items() if k not in ["text", "text_preview"]}
                    }
                )
                # Store score in metadata instead of attribute (Document is Pydantic model)
                documents.append(doc)
            
            filter_msg = f" with filter {metadata_filter}" if metadata_filter else ""
            self.debug_logs.append(f"Found {len(documents)} matching documents for query: '{query}'{filter_msg}")
            return documents
        except Exception as e:
            self.debug_logs.append(f"Error during similarity search: {str(e)}")
            import traceback
            self.debug_logs.append(f"Traceback: {traceback.format_exc()}")
            return []
    
    def get_document_content(self) -> str:
        """Return the original document content."""
        return self.document_content

# Utility functions for other files to use
def initialize_pinecone(api_key, index_name, cohere_api_key=None, debug_logs=None):
    """Initialize PineconeManager and load document data from JSON RAG file"""
    manager = PineconeManager(api_key, index_name, debug_logs=debug_logs)
    
    # Process documents directly from JSON file (không cần load_document_file trước)
    # Hàm process_documents sẽ tự động load từ book_rag.json
    documents = manager.process_documents()
    
    if documents:
        # Add documents to index, default to not deleting existing data
        force_reindex = False  # Set to True to recreate index
        manager.add_documents_to_index(documents, force_reindex)
    
    # Load full document content for retrieval
    manager.load_document_file()
    
    return manager

def search_pinecone(manager, query, top_k=5, metadata_filter=None):
    """Search for relevant documents in Pinecone index
    
    Args:
        manager: PineconeManager instance
        query: Search query string
        top_k: Number of results to return
        metadata_filter: Optional metadata filter, e.g.:
            {"tags": {"$in": ["học phí"]}}
            {"source": {"$eq": "tuition_2025.txt"}}
    """
    if not manager:
        return "Chưa khởi tạo kết nối đến Pinecone"
    
    results = manager.similarity_search(query, top_k=top_k, metadata_filter=metadata_filter)
    
    if not results:
        return "Không tìm thấy thông tin liên quan trong tài liệu"
    
    # Format results with scores
    formatted_results = []
    for i, doc in enumerate(results):
        # Get score from metadata
        score = doc.metadata.get("score", 0.0)
        formatted_results.append(f"--- Ket qua #{i+1} - Do lien quan: {score:.2f} ---")
        formatted_results.append(doc.page_content.strip())
        formatted_results.append("")
    
    return "\n".join(formatted_results)

def get_full_document_content(manager):
    """Return the full original document content"""
    if not manager:
        return "Chưa khởi tạo kết nối đến Pinecone"
    
    # Lấy nội dung từ manager
    content = manager.get_document_content()
    
    # Kiểm tra nếu content rỗng thì đọc trực tiếp từ file
    if not content or len(content.strip()) == 0:
        try:
            import json
            # Đọc từ file JSON RAG mặc định
            with open("documents/book_rag.json", 'r', encoding='utf-8') as file:
                data = json.load(file)
                
            # Gộp tất cả text từ các chunks
            content_parts = []
            for item in data:
                if 'text' in item:
                    content_parts.append(item['text'])
            
            content = '\n\n'.join(content_parts)
            
            # Cập nhật lại content trong manager nếu có thể
            if hasattr(manager, 'document_content'):
                manager.document_content = content
        except Exception as e:
            return f"Không thể đọc file tài liệu: {str(e)}"
    
    return content
    return content