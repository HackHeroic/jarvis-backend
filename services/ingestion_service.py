import os
import uuid
import time
from typing import Dict, Any
from werkzeug.utils import secure_filename
import firecrawl
from docling.document_converter import DocumentConverter
import tempfile

class IngestionService:
    def __init__(self):
        self.firecrawl_api_key = os.getenv("FIRECRAWL_API_KEY")
        self.firecrawl_client = firecrawl.FirecrawlApp(api_key=self.firecrawl_api_key) if self.firecrawl_api_key else None
        self.docling_converter = DocumentConverter()
        
    def process_file(self, file, file_type: str, max_size: int = 50 * 1024 * 1024) -> Dict[str, Any]:
        """
        Process uploaded file (PDF or image) using Docling
        max_size: Maximum file size in bytes (default 50MB)
        """
        tmp_path = None
        try:
            process_start = time.time()
            print(f"INFO: Starting to process file: {file.filename}, type: {file_type}")
            
            # Validate file type
            allowed_types = {"pdf", "image"}
            if file_type not in allowed_types:
                return {"error": f"Unsupported file type: {file_type}. Allowed types: {', '.join(allowed_types)}"}
            
            # Validate file extension
            filename = secure_filename(file.filename)
            ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
            
            if file_type == "pdf" and ext != "pdf":
                return {"error": f"File extension '{ext}' does not match PDF type. Please upload a .pdf file."}
            
            if file_type == "image" and ext not in ["jpg", "jpeg", "png", "gif", "webp"]:
                return {"error": f"File extension '{ext}' is not a supported image format. Please upload JPG, PNG, GIF, or WebP."}
            
            # File size already checked in app.py, but verify again for safety
            file.seek(0, 2)  # Seek to end
            file_size = file.tell()
            file.seek(0)  # Reset to beginning
            
            if file_size > max_size:
                size_mb = max_size / (1024 * 1024)
                return {"error": f"File too large ({file_size / (1024*1024):.1f}MB). Maximum size is {size_mb:.0f}MB"}
            
            if file_size == 0:
                return {"error": "File is empty. Please upload a valid file."}
            
            print(f"INFO: File size: {file_size} bytes ({file_size / (1024*1024):.2f}MB)")
            
            # Save file temporarily - read file content and write it properly
            save_start = time.time()
            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{file_type}") as tmp_file:
                # Read file content and write to temp file
                file.seek(0)  # Reset file pointer
                file_content = file.read()
                tmp_file.write(file_content)
                tmp_file.flush()  # Ensure data is written to disk
                os.fsync(tmp_file.fileno())  # Force write to disk
                tmp_path = tmp_file.name
            save_time = time.time() - save_start
            print(f"INFO: Saved file to temporary path: {tmp_path}, size: {len(file_content)} bytes (took {save_time:.2f}s)")
            
            # Convert document using Docling
            docling_start = time.time()
            print(f"INFO: Starting Docling conversion for {file_type} file...")
            if file_type == "pdf":
                result = self.docling_converter.convert(tmp_path)
            elif file_type == "image":
                result = self.docling_converter.convert(tmp_path)
            else:
                return {"error": f"Unsupported file type: {file_type}"}
            docling_time = time.time() - docling_start
            print(f"INFO: Docling conversion completed in {docling_time:.2f}s")
            
            # Extract text content from docling result
            # According to docling docs: converter.convert() returns a result object with .document property
            extract_start = time.time()
            text_content = None
            try:
                print(f"INFO: Extracting text content from Docling result...")
                # Try the documented pattern: result.document.export_to_markdown()
                if hasattr(result, 'document') and hasattr(result.document, 'export_to_markdown'):
                    text_content = result.document.export_to_markdown()
                    print(f"INFO: Extracted content using result.document.export_to_markdown(), length: {len(text_content) if text_content else 0}")
                # Alternative: result might be the document directly
                elif hasattr(result, 'export_to_markdown'):
                    text_content = result.export_to_markdown()
                    print(f"INFO: Extracted content using result.export_to_markdown(), length: {len(text_content) if text_content else 0}")
                # Try accessing as dict and extracting text
                elif hasattr(result, 'to_dict'):
                    doc_dict = result.to_dict()
                    if isinstance(doc_dict, dict):
                        # Try to extract text from dict structure
                        text_content = str(doc_dict)
                        print(f"INFO: Extracted content using to_dict(), length: {len(text_content) if text_content else 0}")
                # Fallback to string representation
                else:
                    text_content = str(result)
                    print(f"INFO: Using string representation, length: {len(text_content) if text_content else 0}")
                
                # Ensure we have some content
                if not text_content or len(text_content.strip()) == 0:
                    print(f"WARNING: Docling returned empty content, using string representation")
                    text_content = str(result)
                    
            except Exception as extract_error:
                print(f"WARNING: Error extracting text from docling document: {extract_error}")
                import traceback
                traceback.print_exc()
                # Fallback to string representation
                text_content = str(result)
            extract_time = time.time() - extract_start
            print(f"INFO: Text extraction took {extract_time:.2f}s")
            
            # Clean up temp file
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                    print(f"INFO: Cleaned up temporary file: {tmp_path}")
                except Exception as cleanup_error:
                    print(f"WARNING: Failed to clean up temp file {tmp_path}: {cleanup_error}")
            
            # Validate extracted content
            if not text_content or len(text_content.strip()) == 0:
                return {"error": "No text content could be extracted from the file. The file may be corrupted, password-protected, or contain only images without text."}
            
            # Store in vector DB (will be handled by RAG service)
            source_id = str(uuid.uuid4())
            
            total_time = time.time() - process_start
            print(f"SUCCESS: File processed successfully in {total_time:.2f}s. ID: {source_id}, Name: {secure_filename(file.filename)}, Content length: {len(text_content)}")
            print(f"   Breakdown: save={save_time:.2f}s, docling={docling_time:.2f}s, extract={extract_time:.2f}s")
            
            return {
                "id": source_id,
                "type": file_type,
                "name": secure_filename(file.filename),
                "content": text_content,
            }
        except FileNotFoundError as e:
            error_msg = f"File not found: {str(e)}"
            print(f"ERROR: {error_msg}")
            return {"error": "File not found. Please ensure the file exists and try again."}
        except PermissionError as e:
            error_msg = f"Permission denied: {str(e)}"
            print(f"ERROR: {error_msg}")
            return {"error": "Permission denied processing file. Please check file permissions."}
        except ValueError as e:
            error_msg = f"Invalid file format: {str(e)}"
            print(f"ERROR: {error_msg}")
            return {"error": f"Invalid file format. {str(e)}"}
        except Exception as e:
            # Clean up temp file on error
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                    print(f"INFO: Cleaned up temporary file after error: {tmp_path}")
                except Exception as cleanup_error:
                    print(f"WARNING: Failed to clean up temp file after error {tmp_path}: {cleanup_error}")
            
            error_str = str(e).lower()
            if "corrupted" in error_str or "invalid" in error_str:
                error_msg = "File appears to be corrupted or in an invalid format. Please try a different file."
            elif "password" in error_str or "encrypted" in error_str:
                error_msg = "File appears to be password-protected or encrypted. Please remove password protection and try again."
            elif "memory" in error_str or "too large" in error_str:
                error_msg = "File is too large to process. Please try a smaller file or split it into multiple files."
            else:
                error_msg = f"Failed to process file: {str(e)}"
            
            print(f"ERROR: Docling processing error: {error_msg}")
            import traceback
            traceback.print_exc()
            return {"error": error_msg}
    
    def process_file_at_path(self, file_path: str, file_type: str) -> Dict[str, Any]:
        """
        Process file from file path (for background processing)
        Similar to process_file but takes a file path instead of file object
        """
        try:
            process_start = time.time()
            print(f"INFO: [Background] Processing file from path: {file_path}, type: {file_type}")
            
            # Validate file exists
            if not os.path.exists(file_path):
                return {"error": f"File not found: {file_path}"}
            
            # Convert document using Docling
            docling_start = time.time()
            print(f"INFO: [Background] Starting Docling conversion for {file_type} file...")
            if file_type == "pdf":
                result = self.docling_converter.convert(file_path)
            elif file_type == "image":
                result = self.docling_converter.convert(file_path)
            else:
                return {"error": f"Unsupported file type: {file_type}"}
            docling_time = time.time() - docling_start
            print(f"INFO: [Background] Docling conversion completed in {docling_time:.2f}s")
            
            # Extract text content from docling result
            extract_start = time.time()
            text_content = None
            try:
                if hasattr(result, 'document') and hasattr(result.document, 'export_to_markdown'):
                    text_content = result.document.export_to_markdown()
                elif hasattr(result, 'export_to_markdown'):
                    text_content = result.export_to_markdown()
                elif hasattr(result, 'to_dict'):
                    doc_dict = result.to_dict()
                    if isinstance(doc_dict, dict):
                        text_content = str(doc_dict)
                else:
                    text_content = str(result)
                
                if not text_content or len(text_content.strip()) == 0:
                    text_content = str(result)
                    
            except Exception as extract_error:
                print(f"WARNING: [Background] Error extracting text: {extract_error}")
                text_content = str(result)
            
            extract_time = time.time() - extract_start
            print(f"INFO: [Background] Text extraction took {extract_time:.2f}s")
            
            # Validate extracted content
            if not text_content or len(text_content.strip()) == 0:
                return {"error": "No text content could be extracted from the file."}
            
            total_time = time.time() - process_start
            print(f"SUCCESS: [Background] File processed successfully in {total_time:.2f}s. Content length: {len(text_content)}")
            
            filename = os.path.basename(file_path)
            return {
                "type": file_type,
                "name": secure_filename(filename),
                "content": text_content,
            }
        except Exception as e:
            error_str = str(e).lower()
            if "corrupted" in error_str or "invalid" in error_str:
                error_msg = "File appears to be corrupted or in an invalid format."
            elif "password" in error_str or "encrypted" in error_str:
                error_msg = "File appears to be password-protected or encrypted."
            elif "memory" in error_str or "too large" in error_str:
                error_msg = "File is too large to process."
            else:
                error_msg = f"Failed to process file: {str(e)}"
            
            print(f"ERROR: [Background] Docling processing error: {error_msg}")
            import traceback
            traceback.print_exc()
            return {"error": error_msg}
    
    def crawl_url(self, url: str) -> Dict[str, Any]:
        """Crawl URL using Firecrawl"""
        try:
            if not self.firecrawl_client:
                return {"error": "Firecrawl API key not configured"}
            
            # Scrape the URL
            result = self.firecrawl_client.scrape_url(url, params={
                "formats": ["markdown"],
                "includeTags": ["article", "main", "content"],
            })
            
            if not result or "markdown" not in result:
                return {"error": "Failed to crawl URL"}
            
            content = result.get("markdown", "")
            source_id = str(uuid.uuid4())
            
            return {
                "id": source_id,
                "type": "url",
                "name": url,
                "url": url,
                "content": content,
            }
        except Exception as e:
            return {"error": f"Failed to crawl URL: {str(e)}"}

