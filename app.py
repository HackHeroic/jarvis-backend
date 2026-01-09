from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
import os
import threading
import time
import uuid
from werkzeug.utils import secure_filename
from pathlib import Path

# Load environment variables FIRST, before importing services
# This ensures JWT_SECRET_KEY is available when auth_service is instantiated
load_dotenv()

from services.ingestion_service import IngestionService
from services.rag_service import RAGService
from services.scheduling_service import SchedulingService
from services.auth_service import auth_service, require_auth
from services.database_service import db_service
from services.vector_store import VectorStore
from services.memory_service import memory_service

app = Flask(__name__)
CORS(app)

# Create temp uploads directory if it doesn't exist
TEMP_UPLOADS_DIR = Path("temp_uploads")
TEMP_UPLOADS_DIR.mkdir(exist_ok=True)

# Initialize services
ingestion_service = IngestionService()
rag_service = RAGService()
scheduling_service = SchedulingService()
vector_store = VectorStore()

# Initialize database tables on startup
from models import init_db, Base, engine
try:
    Base.metadata.create_all(bind=engine)
    print("✅ Database tables initialized")
except Exception as e:
    print(f"Warning: Could not initialize database tables: {e}")

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy"}), 200

@app.route("/api/auth/google", methods=["POST"])
def google_auth():
    try:
        data = request.get_json()
        id_token = data.get("idToken")
        
        if not id_token:
            return jsonify({"error": "No ID token provided"}), 400
        
        user_info = auth_service.verify_google_token(id_token)
        if not user_info:
            return jsonify({"error": "Invalid token"}), 401
        
        # Get or create user in database
        user = db_service.get_or_create_user(
            google_id=user_info["id"],
            email=user_info["email"],
            name=user_info.get("name"),
            picture=user_info.get("picture")
        )
        
        # Generate JWT token
        jwt_token = auth_service.generate_jwt_token(
            user_id=user.id,
            email=user.email,
            additional_claims={"name": user.name}
        )
        
        return jsonify({
            "token": jwt_token,
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "picture": user.picture
            }
        }), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

def _process_file_and_store_async(file_path: str, source_id: str, user_id: str, file_type: str, original_filename: str):
    """Background processing: Extract text, chunk, store in SQL, create embeddings in Milvus"""
    start_time = time.time()
    
    # Create a NEW database service instance with its own session for this background thread
    # This prevents SQLAlchemy concurrency errors when multiple threads access the database
    from services.database_service import DatabaseService
    thread_db_service = DatabaseService()
    
    try:
        print(f"INFO: [Background] Starting file processing for source {source_id} (user: {user_id})")
        
        # Update status to processing
        print(f"INFO: [Background] Updating status to 'processing' for source {source_id}")
        updated_source = thread_db_service.update_source_status(source_id, "processing", vector_db_stored=False)
        if updated_source:
            print(f"INFO: [Background] Status updated successfully. Current status: {updated_source.status}")
        else:
            print(f"WARNING: [Background] Failed to update status - source not found")
        
        # Step 1: Process file with Docling (extract text)
        print(f"INFO: [Background] Step 1/4: Extracting text from file...")
        result = ingestion_service.process_file_at_path(file_path, file_type)
        
        if "error" in result:
            print(f"ERROR: [Background] File processing failed: {result.get('error')}")
            thread_db_service.update_source_status(source_id, "failed", vector_db_stored=False)
            # Update source with error message
            try:
                source = thread_db_service.get_source_by_id(source_id, user_id)
                if source:
                    source.content = f"Error: {result.get('error')}"
                    thread_db_service.get_session().commit()
            except Exception as e:
                print(f"WARNING: [Background] Could not update source with error: {e}")
            return
        
        content = result.get("content")
        if not content:
            print(f"ERROR: [Background] No content extracted from file")
            thread_db_service.update_source_status(source_id, "failed", vector_db_stored=False)
            return
        
        # Update source with extracted content
        try:
            from models import Source
            db = thread_db_service.get_session()
            source = db.query(Source).filter(Source.id == source_id).first()
            if source:
                source.content = content
                source.fileSize = len(content.encode('utf-8'))
                db.commit()
                print(f"INFO: [Background] Updated source with extracted content ({len(content)} chars)")
        except Exception as e:
            print(f"WARNING: [Background] Could not update source content: {e}")
        
        print(f"INFO: [Background] Extracted {len(content)} characters from file")
        
        # Step 2: Chunk text
        print(f"INFO: [Background] Step 2/4: Chunking text...")
        chunks = vector_store.chunk_text(content)
        print(f"INFO: [Background] Chunked into {len(chunks)} chunks")
        
        # Step 3: Store chunks in SQL
        print(f"INFO: [Background] Step 3/4: Storing chunks in database...")
        chunks_data = []
        for idx, chunk_text in enumerate(chunks):
            chunks_data.append({
                "text": chunk_text,
                "start_char": None,
                "end_char": None,
                "metadata": {"source_type": file_type, "source_name": original_filename}
            })
        
        db_chunks = thread_db_service.create_chunks(source_id, user_id, chunks_data)
        print(f"INFO: [Background] Stored {len(db_chunks)} chunks in SQL")
        
        # Step 4: Generate embeddings and store in Milvus
        print(f"INFO: [Background] Step 4/4: Generating embeddings and storing in vector DB...")
        embeddings = vector_store.embedding_model.encode(
            chunks, 
            show_progress_bar=False,
            batch_size=32,
            convert_to_numpy=True
        ).tolist()
        print(f"INFO: [Background] Generated {len(embeddings)} embeddings")
        
        milvus_data = []
        for db_chunk, embedding in zip(db_chunks, embeddings):
            milvus_data.append({
                "chunk_id": db_chunk.id,
                "embedding": embedding
            })
        
        milvus_ids = vector_store.add_embeddings(milvus_data, user_id, source_id)
        print(f"INFO: [Background] Stored {len(milvus_ids)} embeddings in Milvus")
        
        # Link Milvus IDs back to chunks
        for db_chunk, milvus_id in zip(db_chunks, milvus_ids):
            thread_db_service.update_chunk_milvus_id(db_chunk.id, milvus_id)
        
        # Update source status to completed
        print(f"INFO: [Background] Updating status to 'completed' for source {source_id}")
        updated_source = thread_db_service.update_source_status(source_id, "completed", vector_db_stored=True)
        if updated_source:
            print(f"INFO: [Background] Status updated successfully. Current status: {updated_source.status}, vectorDbStored: {updated_source.vectorDbStored}")
        else:
            print(f"WARNING: [Background] Failed to update status to completed - source not found")
        
        elapsed = time.time() - start_time
        print(f"SUCCESS: [Background] Processed {len(chunks)} chunks for source {source_id} in {elapsed:.2f}s")
        
    except Exception as e:
        elapsed = time.time() - start_time
        print(f"ERROR: [Background] Failed to process {source_id} after {elapsed:.2f}s: {e}")
        import traceback
        traceback.print_exc()
        
        # Update source status to failed
        try:
            thread_db_service.update_source_status(source_id, "failed", vector_db_stored=False)
        except Exception as db_error:
            print(f"ERROR: [Background] Could not update status to failed: {db_error}")
    finally:
        # Clean up database session for this thread
        try:
            thread_db_service.close_session()
            print(f"INFO: [Background] Closed database session for source {source_id}")
        except Exception as e:
            print(f"WARNING: [Background] Could not close database session: {e}")
        
        # Clean up temp file
        try:
            if os.path.exists(file_path):
                os.unlink(file_path)
                print(f"INFO: [Background] Cleaned up temp file: {file_path}")
        except Exception as e:
            print(f"WARNING: [Background] Could not clean up temp file {file_path}: {e}")

@app.route("/api/upload", methods=["POST"])
@require_auth
def upload(user_id, user_email):
    upload_start_time = time.time()
    try:
        print(f"INFO: [Upload] ===== Upload request received for user: {user_id} =====")
        print(f"INFO: [Upload] Request method: {request.method}, Content-Type: {request.content_type}")
        
        if "file" not in request.files:
            print(f"ERROR: [Upload] No file in request.files. Available keys: {list(request.files.keys())}")
            return jsonify({"error": "No file provided"}), 400
        
        file = request.files["file"]
        file_type = request.form.get("type", "pdf")
        
        if not file.filename:
            print(f"ERROR: [Upload] No filename in file object")
            return jsonify({"error": "No file selected"}), 400
        
        # Validate file type
        allowed_types = {"pdf", "image"}
        if file_type not in allowed_types:
            return jsonify({"error": f"Invalid file type: {file_type}. Allowed types: {', '.join(allowed_types)}"}), 400
        
        print(f"INFO: [Upload] Uploading file: {file.filename}, type: {file_type} for user: {user_id}")
        
        # Quick file size check
        max_file_size = int(os.getenv("MAX_FILE_SIZE", 50 * 1024 * 1024))  # Default 50MB
        file.seek(0, 2)  # Seek to end
        file_size = file.tell()
        file.seek(0)  # Reset to beginning
        
        print(f"INFO: [Upload] File size: {file_size} bytes ({file_size / (1024*1024):.2f} MB)")
        
        if file_size > max_file_size:
            size_mb = max_file_size / (1024 * 1024)
            print(f"ERROR: [Upload] File too large: {file_size / (1024*1024):.1f}MB > {size_mb:.0f}MB")
            return jsonify({"error": f"File too large ({file_size / (1024*1024):.1f}MB). Maximum size is {size_mb:.0f}MB"}), 400
        
        if file_size == 0:
            print(f"ERROR: [Upload] File is empty")
            return jsonify({"error": "File is empty"}), 400
        
        # Generate unique source ID
        source_id = str(uuid.uuid4())
        print(f"INFO: [Upload] Generated source ID: {source_id}")
        
        # Save file to temp directory immediately
        secure_name = secure_filename(file.filename)
        temp_file_path = TEMP_UPLOADS_DIR / f"{source_id}_{secure_name}"
        
        try:
            file.save(str(temp_file_path))
            print(f"INFO: [Upload] File saved to {temp_file_path} ({file_size} bytes)")
        except Exception as e:
            print(f"ERROR: [Upload] Failed to save file: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({"error": f"Failed to save file: {str(e)}"}), 500
        
        # Create source in database with "uploading" status
        source = db_service.create_source(
            user_id=user_id,
            source_type=file_type,
            name=secure_name,
            original_name=file.filename,
            content=None,  # Will be populated during processing
            file_size=file_size,
            status="uploading"  # Initial status - will change to "processing" then "completed"
        )
        
        # Update source ID to match the one we generated (or use the one from DB)
        source_id = source.id
        
        # Start background processing thread
        thread = threading.Thread(
            target=_process_file_and_store_async,
            args=(str(temp_file_path), source_id, user_id, file_type, file.filename),
            daemon=True
        )
        thread.start()
        print(f"INFO: [Upload] Started background processing thread for source {source_id} (thread ID: {thread.ident})")
        
        total_time = time.time() - upload_start_time
        print(f"SUCCESS: [Upload] Upload accepted in {total_time:.3f}s. Processing in background.")
        print(f"INFO: [Upload] Returning 202 response with source_id: {source_id}")
        
        # Return 202 Accepted immediately - processing started in background
        response_data = {
            "status": "upload_complete",
            "message": "File uploaded successfully. Processing started in background.",
            "id": source_id,
            "type": file_type,
            "name": secure_name,
            "status": "uploading"  # Initial status - will change to "processing" then "completed"
        }
        print(f"INFO: [Upload] Response data: {response_data}")
        return jsonify(response_data), 202
        
    except Exception as e:
        total_time = time.time() - upload_start_time
        print(f"ERROR: [Upload] Upload error after {total_time:.2f}s: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/crawl", methods=["POST"])
@require_auth
def crawl(user_id, user_email):
    try:
        data = request.get_json()
        url = data.get("url")
        
        if not url:
            return jsonify({"error": "No URL provided"}), 400
        
        result = ingestion_service.crawl_url(url)
        
        if "error" in result:
            return jsonify(result), 400
        
        # Create source in database
        source = db_service.create_source(
            user_id=user_id,
            source_type="url",
            name=result.get("name", url),
            original_name=url,
            content=result.get("content"),
            url=url,
        )
        
        # Start background processing
        if result.get("content"):
            thread = threading.Thread(
                target=_process_and_store_async,
                args=(source.id, user_id, result.get("content"), "url", result.get("name", url)),
                daemon=True
            )
            thread.start()
        
        return jsonify({
            "id": source.id,
            "type": "url",
            "name": result.get("name", url),
            "url": url,
            "vector_db_processing": True
        }), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/chat", methods=["POST"])
@require_auth
def chat(user_id, user_email):
    try:
        data = request.get_json()
        message = data.get("message")
        conversation_id = data.get("conversation_id")  # Optional: for persistent conversations
        history = data.get("history", [])  # Fallback for in-memory history
        source_ids = data.get("source_ids")  # Optional: list of active source IDs (NotebookLM-style context control)
        
        if not message:
            return jsonify({"error": "No message provided"}), 400
        
        # Log source filtering for debugging
        if source_ids is not None:
            if len(source_ids) == 0:
                print(f"DEBUG: [Chat] No sources selected - will return empty results")
            else:
                print(f"DEBUG: [Chat] Filtering by {len(source_ids)} active source(s): {source_ids}")
        else:
            print(f"DEBUG: [Chat] No source filtering - searching all sources for user {user_id}")
        
        # Get or create conversation
        try:
            conversation_id = memory_service.get_or_create_conversation(
                user_id=user_id,
                conversation_id=conversation_id
            )
        except Exception as conv_error:
            print(f"Warning: Could not get/create conversation: {conv_error}")
            conversation_id = None
        
        # Query with user_id and conversation_id for persistent history
        # If source_ids provided, only search within those sources (NotebookLM-style context control)
        result = rag_service.query(
            question=message, 
            user_id=user_id, 
            conversation_id=conversation_id,
            history=history,  # Fallback if conversation_id not available
            source_ids=source_ids  # Filter by active sources if provided
        )
        
        # Include conversation_id in response
        result["conversation_id"] = conversation_id
        
        return jsonify(result), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/sources", methods=["GET"])
@require_auth
def get_sources(user_id, user_email):
    """Get all sources for the authenticated user"""
    try:
        sources = db_service.get_user_sources(user_id)
        
        return jsonify([{
            "id": s.id,
            "type": s.type,
            "name": s.name,
            "status": s.status,
            "vectorDbStored": s.vectorDbStored == "true" if isinstance(s.vectorDbStored, str) else s.vectorDbStored,
            "createdAt": s.createdAt.isoformat() if s.createdAt else None
        } for s in sources]), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/sources/<source_id>/status", methods=["GET"])
@require_auth
def get_source_status(user_id, user_email, source_id):
    """Get processing status for a specific source"""
    try:
        print(f"INFO: Status check request for source {source_id} (user: {user_id})")
        source = db_service.get_source_by_id(source_id, user_id)
        
        if not source:
            print(f"WARNING: Source {source_id} not found for user {user_id}")
            return jsonify({"error": "Source not found"}), 404
        
        status_response = {
            "id": source.id,
            "status": source.status,  # "uploading", "processing", "completed", "failed"
            "vectorDbStored": source.vectorDbStored == "true" if isinstance(source.vectorDbStored, str) else source.vectorDbStored,
            "name": source.name,
            "type": source.type,
            "createdAt": source.createdAt.isoformat() if source.createdAt else None,
            "updatedAt": source.updatedAt.isoformat() if source.updatedAt else None
        }
        
        print(f"INFO: Returning status for source {source_id}: {status_response['status']} (vectorDbStored: {status_response['vectorDbStored']})")
        return jsonify(status_response), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"ERROR: Status check failed for source {source_id}: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/conversations", methods=["GET"])
@require_auth
def get_conversations(user_id, user_email):
    """Get all conversations for the authenticated user"""
    try:
        limit = request.args.get("limit", 50, type=int)
        conversations = memory_service.get_user_conversations(user_id, limit)
        
        return jsonify([{
            "id": c.id,
            "title": c.title,
            "createdAt": c.createdAt.isoformat() if c.createdAt else None,
            "updatedAt": c.updatedAt.isoformat() if c.updatedAt else None
        } for c in conversations]), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/conversations/<conversation_id>/messages", methods=["GET"])
@require_auth
def get_conversation_messages(user_id, user_email, conversation_id):
    """Get messages for a specific conversation"""
    try:
        limit = request.args.get("limit", 50, type=int)
        # Verify conversation belongs to user
        conv = db_service.get_conversation_by_id(conversation_id, user_id)
        if not conv:
            return jsonify({"error": "Conversation not found"}), 404
        
        messages = memory_service.get_conversation_history(conversation_id, limit)
        
        return jsonify(messages), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/preferences", methods=["GET"])
@require_auth
def get_preferences(user_id, user_email):
    """Get user preferences"""
    try:
        preferences = memory_service.get_user_preferences(user_id)
        
        return jsonify(preferences), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/preferences", methods=["POST"])
@require_auth
def update_preferences(user_id, user_email):
    """Update user preferences"""
    try:
        data = request.get_json()
        preferences = data.get("preferences", {})
        
        if not isinstance(preferences, dict):
            return jsonify({"error": "Preferences must be a JSON object"}), 400
        
        result = memory_service.update_user_preferences(user_id, preferences)
        
        return jsonify({
            "id": result.id,
            "preferences": result.preferences
        }), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/schedule/preview", methods=["POST"])
@require_auth
def schedule_preview(user_id, user_email):
    """Preview tasks before scheduling"""
    try:
        data = request.get_json()
        query = data.get("query")
        
        if not query:
            return jsonify({"error": "No query provided"}), 400
        
        result = scheduling_service.extract_tasks_only(query)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/schedule", methods=["POST"])
@require_auth
def schedule(user_id, user_email):
    try:
        data = request.get_json()
        query = data.get("query")
        tasks = data.get("tasks")  # Optional: tasks can be pre-extracted and edited
        
        if not query:
            return jsonify({"error": "No query provided"}), 400
        
        result = scheduling_service.create_schedule(query, tasks)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/debug/vector-db", methods=["GET"])
def debug_vector_db():
    """Debug endpoint to check vector DB status"""
    try:
        from services.vector_store import VectorStore
        from pymilvus import utility
        
        store = VectorStore()
        
        # Check if collection exists
        has_collection = False
        num_entities = 0
        collection_loaded = False
        
        if store.collection:
            try:
                has_collection = utility.has_collection(store.collection_name)
                if has_collection:
                    # Get collection stats
                    num_entities = store.collection.num_entities
                    # Check if collection is loaded (try to query it)
                    try:
                        # Try a simple query to see if it's loaded
                        store.collection.load()
                        collection_loaded = True
                    except:
                        collection_loaded = False
            except Exception as e:
                print(f"Error checking collection status: {e}")
        
        # Try a test search
        test_search_success = False
        test_results_count = 0
        if store.collection and has_collection:
            try:
                test_results = store.search("test", top_k=1)
                test_search_success = True
                test_results_count = len(test_results)
            except Exception as e:
                test_results_count = -1
        
        return jsonify({
            "collection_exists": has_collection,
            "collection_name": store.collection_name,
            "collection_loaded": collection_loaded,
            "num_entities": num_entities,
            "test_search_success": test_search_success,
            "test_results_count": test_results_count,
            "milvus_connected": store.collection is not None,
            "milvus_host": store.milvus_host,
            "milvus_port": store.milvus_port
        }), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/debug/search", methods=["POST"])
def debug_search():
    """Debug endpoint to test vector search"""
    try:
        data = request.get_json()
        query = data.get("query", "")
        top_k = data.get("top_k", 5)
        
        if not query:
            return jsonify({"error": "No query provided"}), 400
        
        from services.vector_store import VectorStore
        store = VectorStore()
        
        if not store.collection:
            return jsonify({
                "error": "Vector store collection not available",
                "query": query,
                "num_results": 0,
                "results": []
            }), 500
        
        results = store.search(query, top_k=top_k)
        
        return jsonify({
            "query": query,
            "num_results": len(results),
            "results": [
                {
                    "source_id": doc.get("source_id"),
                    "text_preview": doc.get("text", "")[:200] + "..." if len(doc.get("text", "")) > 200 else doc.get("text", ""),
                    "text_length": len(doc.get("text", "")),
                    "score": doc.get("score"),
                    "metadata": doc.get("metadata")
                }
                for doc in results
            ]
        }), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5001)
