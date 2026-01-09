import os
import time
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
from sentence_transformers import SentenceTransformer
import numpy as np
from typing import List, Dict, Any

class VectorStore:
    def __init__(self):
        self.milvus_host = os.getenv("MILVUS_HOST", "localhost")
        self.milvus_port = int(os.getenv("MILVUS_PORT", "19530"))
        self.collection_name = "jarvis_embeddings"  # Changed name - only embeddings
        self.embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
        self.dimension = 384  # Dimension for all-MiniLM-L6-v2
        
        # Connect to Milvus
        self._connect()
        self._setup_collection()
    
    def _connect(self):
        """Connect to Milvus"""
        try:
            connections.connect(
                alias="default",
                host=self.milvus_host,
                port=self.milvus_port
            )
            print(f"✅ Milvus vector DB connected successfully at {self.milvus_host}:{self.milvus_port}")
        except Exception as e:
            print(f"Warning: Could not connect to Milvus: {e}")
            print("Vector store operations will be limited")
    
    def _setup_collection(self):
        """Setup Milvus collection - ONLY embeddings, no text"""
        try:
            if utility.has_collection(self.collection_name):
                self.collection = Collection(self.collection_name)
                try:
                    self.collection.load()
                    num_entities = self.collection.num_entities
                    print(f"✅ Milvus collection '{self.collection_name}' loaded ({num_entities} entities)")
                except Exception as load_error:
                    print(f"Warning: Could not load collection: {load_error}")
            else:
                # Schema: Only embeddings and references (no text storage)
                fields = [
                    FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
                    FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=255),  # Reference to SQL chunk
                    FieldSchema(name="user_id", dtype=DataType.VARCHAR, max_length=255),
                    FieldSchema(name="source_id", dtype=DataType.VARCHAR, max_length=255),
                    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.dimension),
                ]
                schema = CollectionSchema(fields, "Jarvis embeddings collection")
                self.collection = Collection(self.collection_name, schema)
                
                index_params = {
                    "metric_type": "L2",
                    "index_type": "IVF_FLAT",
                    "params": {"nlist": 128}
                }
                self.collection.create_index("embedding", index_params)
                self.collection.load()
                print(f"✅ Milvus collection '{self.collection_name}' created")
        except Exception as e:
            print(f"Warning: Could not setup collection: {e}")
            self.collection = None
    
    def chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
        """
        Improved chunking with sentence boundaries
        Splits text into chunks while preserving sentence boundaries
        """
        import re
        
        # Split by sentences (preserve sentence endings)
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_words = sentence.split()
            sentence_length = len(sentence_words)
            
            # If adding this sentence would exceed chunk size
            if current_length + sentence_length > chunk_size and current_chunk:
                # Save current chunk
                chunks.append(" ".join(current_chunk))
                
                # Start new chunk with overlap
                if overlap > 0 and len(current_chunk) > 0:
                    # Take last N words for overlap
                    overlap_words = current_chunk[-overlap:] if len(current_chunk) > overlap else current_chunk
                    current_chunk = overlap_words + [sentence]
                    current_length = len(overlap_words) + sentence_length
                else:
                    current_chunk = [sentence]
                    current_length = sentence_length
            else:
                current_chunk.append(sentence)
                current_length += sentence_length
        
        # Add remaining chunk
        if current_chunk:
            chunks.append(" ".join(current_chunk))
        
        # Fallback: if no sentences found, use word-based chunking
        if not chunks:
            words = text.split()
            for i in range(0, len(words), chunk_size - overlap):
                chunk = " ".join(words[i:i + chunk_size])
                if chunk.strip():
                    chunks.append(chunk)
        
        return chunks
    
    def add_embeddings(self, chunks_data: List[Dict[str, Any]], user_id: str, source_id: str) -> List[int]:
        """
        Add embeddings to Milvus (embeddings only, no text)
        chunks_data: List of {chunk_id, embedding}
        Returns: List of Milvus IDs
        """
        if not self.collection:
            print(f"ERROR: Collection not available")
            return []
        
        try:
            add_start = time.time()
            
            # Prepare data for Milvus (embeddings only)
            data = []
            for chunk_data in chunks_data:
                data.append({
                    "chunk_id": chunk_data["chunk_id"],
                    "user_id": user_id,
                    "source_id": source_id,
                    "embedding": chunk_data["embedding"],
                })
            
            # Insert embeddings into collection
            insert_start = time.time()
            result = self.collection.insert(data)
            milvus_ids = result.primary_keys  # Get auto-generated IDs
            insert_time = time.time() - insert_start
            
            total_time = time.time() - add_start
            print(f"SUCCESS: Added {len(milvus_ids)} embeddings to Milvus in {total_time:.2f}s (insert: {insert_time:.2f}s)")
            
            return milvus_ids
        except Exception as e:
            print(f"ERROR: Failed to add embeddings: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def search(self, query: str, user_id: str, top_k: int = 5, source_ids: List[str] = None) -> List[Dict[str, Any]]:
        """
        Search embeddings and return chunk_ids for citation lookup
        Returns: List of {chunk_id, source_id, score}
        
        Args:
            query: Search query string
            user_id: User ID to filter by
            top_k: Number of results to return
            source_ids: Optional list of source IDs to filter by (NotebookLM-style context control)
        """
        if not self.collection:
            print(f"WARNING: Cannot search - collection not available")
            return []
        
        try:
            # Ensure collection is loaded
            try:
                self.collection.load()
            except Exception as load_error:
                error_str = str(load_error).lower()
                if "already loaded" not in error_str and "loaded" not in error_str:
                    print(f"Warning: Could not ensure collection is loaded: {load_error}")
            
            # Generate query embedding
            query_embedding = self.embedding_model.encode([query])[0].tolist()
            
            search_params = {
                "metric_type": "L2",
                "params": {"nprobe": 10}
            }
            
            # Build filter expression: always filter by user_id
            expr = f'user_id == "{user_id}"'
            
            # Add source_id filter if provided (NotebookLM-style context control)
            # If empty list is provided, return no results (all sources unchecked)
            if source_ids is not None:
                if len(source_ids) == 0:
                    # Empty list means no sources selected - return empty results
                    print(f"DEBUG: No sources selected - returning empty results")
                    return []
                # Create OR condition for multiple source IDs
                source_conditions = " || ".join([f'source_id == "{sid}"' for sid in source_ids])
                expr = f'({expr}) && ({source_conditions})'
                print(f"DEBUG: Filtering by {len(source_ids)} active source(s): {source_ids}")
            
            results = self.collection.search(
                data=[query_embedding],
                anns_field="embedding",
                param=search_params,
                limit=top_k,
                expr=expr,  # Filter by user_id and optionally source_ids
                output_fields=["chunk_id", "source_id", "user_id"]
            )
            
            search_results = []
            for hits in results:
                for hit in hits:
                    search_results.append({
                        "chunk_id": hit.entity.get("chunk_id"),
                        "source_id": hit.entity.get("source_id"),
                        "score": hit.score
                    })
            
            return search_results
        except Exception as e:
            print(f"ERROR: Error searching vector store: {e}")
            import traceback
            traceback.print_exc()
            return []

