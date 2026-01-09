import os
from typing import List, Dict, Any, Optional
import google.genai as genai
from services.vector_store import VectorStore
from services.database_service import db_service
from services.memory_service import memory_service

class RAGService:
    def __init__(self):
        self.api_key = os.getenv("GOOGLE_API_KEY")
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.vector_store = VectorStore()
        
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
        else:
            self.client = None
    
    def query(
        self, 
        question: str, 
        user_id: str, 
        conversation_id: Optional[str] = None,
        history: List[Dict[str, str]] = None,
        source_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Query the RAG system and return response with citations
        Uses persistent conversation history if conversation_id is provided
        """
        if not self.client:
            return {
                "response": "Error: Google API key not configured. Please set GOOGLE_API_KEY in your environment variables.",
                "citations": []
            }
        
        try:
            # Get conversation history (persistent or in-memory)
            conversation_history = []
            if conversation_id:
                # Get persistent conversation history
                conversation_history = memory_service.get_conversation_history(conversation_id, limit=10)
            elif history:
                # Use provided in-memory history (backward compatibility)
                conversation_history = history
            
            # Search Milvus for relevant chunk IDs
            # If source_ids provided, only search within those sources (NotebookLM-style context control)
            if source_ids:
                print(f"DEBUG: [RAG] Filtering search to {len(source_ids)} active source(s): {source_ids}")
            else:
                print(f"DEBUG: [RAG] No source filtering - searching all sources")
            
            search_results = self.vector_store.search(
                question, 
                user_id, 
                top_k=5,
                source_ids=source_ids
            )
            
            print(f"DEBUG: [RAG] Found {len(search_results)} relevant chunks for query: '{question}'")
            if search_results:
                found_source_ids = set(r["source_id"] for r in search_results)
                print(f"DEBUG: [RAG] Chunks found from sources: {found_source_ids}")
            
            citations = []
            context_parts = []
            
            if search_results:
                # Fetch full text chunks from SQL for citations
                chunk_ids = [r["chunk_id"] for r in search_results]
                
                # Get chunks from database
                chunks = db_service.get_chunks_by_ids(chunk_ids)
                
                # Build context with citations
                for i, (result, chunk) in enumerate(zip(search_results, chunks)):
                    if chunk:
                        context_parts.append(f"[{i+1}] {chunk.text}")
                        
                        # Get source information for citation
                        source = db_service.get_source_by_id(chunk.sourceId, user_id)
                        source_name = source.name if source else "Unknown Source"
                        source_type = source.type if source else "unknown"
                        
                        citations.append({
                            "chunk_id": chunk.id,
                            "source_id": chunk.sourceId,
                            "text": chunk.text,  # Full text for citation detail view
                            "score": result["score"],
                            "index": i + 1,
                            "source_name": source_name,
                            "source_type": source_type
                        })
                        
                        # Create citation record
                        try:
                            db_service.create_citation(
                                source_id=chunk.sourceId,
                                chunk_id=chunk.id,
                                query=question,
                                score=result["score"]
                            )
                        except Exception as cite_error:
                            print(f"Warning: Could not create citation: {cite_error}")
            else:
                print(f"WARNING: No documents found in vector DB for query: '{question}'")
            
            context = "\n\n".join(context_parts)
            
            # Build prompt
            system_prompt = """You are Jarvis, an AI-driven intelligent student planner. 
You help students by answering questions about their uploaded sources, scheduling tasks, and providing guidance.
Be concise, helpful, and focused on actionable advice.
When referencing information from sources, mention the source number in brackets like [1], [2], etc."""
            
            if context:
                prompt = f"""{system_prompt}

Context from uploaded sources:
{context}

Question: {question}

Please provide a helpful answer based on the context above. Reference sources using [1], [2], etc. If the context doesn't contain relevant information, say so."""
            else:
                prompt = f"""{system_prompt}

Question: {question}

Please provide a helpful answer."""
            
            # Add conversation history if available
            if conversation_history:
                # Format history for prompt (last 5 messages)
                recent_history = conversation_history[-5:]
                conversation = "\n".join([
                    f"{'User' if msg['role'] == 'user' else 'Assistant'}: {msg['content']}"
                    for msg in recent_history
                ])
                prompt = f"Previous conversation:\n{conversation}\n\n{prompt}"
            
            # Generate response
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt
            )
            
            response_text = response.text
            
            # Save messages to conversation history if conversation_id provided
            if conversation_id:
                try:
                    # Save user message
                    memory_service.save_conversation_message(
                        conversation_id=conversation_id,
                        role="user",
                        content=question,
                        metadata={"has_citations": len(citations) > 0}
                    )
                    # Save assistant response
                    memory_service.save_conversation_message(
                        conversation_id=conversation_id,
                        role="assistant",
                        content=response_text,
                        citations=[{"chunk_id": c["chunk_id"], "source_id": c["source_id"]} for c in citations],
                        metadata={"citation_count": len(citations)}
                    )
                except Exception as save_error:
                    print(f"Warning: Could not save conversation history: {save_error}")
            
            return {
                "response": response_text,
                "citations": citations
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {
                "response": f"I apologize, but I encountered an error: {str(e)}. Please try again.",
                "citations": []
            }

