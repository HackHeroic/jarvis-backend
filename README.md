# Jarvis Backend

AI-driven intelligent student planner backend with RAG, vector search, and agentic memory.

## Features

- **Document Processing**: PDF and image upload with Docling
- **Vector Search**: Milvus for semantic search
- **RAG System**: Google Gemini-powered question answering with citations
- **User Authentication**: JWT + Google OAuth
- **Agentic Memory**: Persistent conversation history, user preferences, entity extraction
- **Database**: PostgreSQL with SQLAlchemy ORM

## Setup

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Milvus (running on localhost:19530)

### Installation

1. **Install Python dependencies:**
```bash
pip install -r requirements.txt
```

2. **Set up environment variables:**
Create a `.env` file:
```env
# Database
# Format: postgresql://postgres:YOUR_PASSWORD@localhost:5432/jarvis
DATABASE_URL="postgresql://postgres:YOUR_PASSWORD@localhost:5432/jarvis"

# JWT Authentication
JWT_SECRET_KEY="your-secret-key-here-change-in-production"

# Google OAuth
GOOGLE_CLIENT_ID="your-google-client-id"

# Google Gemini API
GOOGLE_API_KEY="your-google-api-key"
GEMINI_MODEL="gemini-2.0-flash"

# Firecrawl API (for URL crawling)
FIRECRAWL_API_KEY="your-firecrawl-api-key"

# Milvus
MILVUS_HOST=localhost
MILVUS_PORT=19530
```

3. **Initialize database tables:**
```bash
python -c "from models import init_db; init_db()"
```

Or the tables will be created automatically on first run.

4. **Start the server:**
```bash
python app.py
```

Server runs on `http://localhost:5000`

## API Endpoints

- `GET /api/health` - Health check
- `POST /api/auth/google` - Google OAuth authentication
- `POST /api/upload` - Upload files (PDF/image)
- `POST /api/chat` - Chat with RAG system
- `GET /api/sources` - Get user's sources
- `POST /api/crawl` - Crawl URL
- `POST /api/schedule/preview` - Preview schedule
- `POST /api/schedule` - Create schedule

## Architecture

- **PostgreSQL**: Stores full text, metadata, user data (via SQLAlchemy)
- **Milvus**: Stores only embeddings (vectors) for semantic search
- **Citation System**: Links Milvus search results back to SQL chunks for full text retrieval

## Database Schema

All models are defined in `models/`:
- User, Source, Chunk, Citation
- Task, Schedule, Note
- Conversation, ConversationMessage (Agentic Memory)
- Entity, EntityRelationship, EntityMention (Knowledge Graph)

## Development

### Database Operations

The database uses SQLAlchemy ORM. All operations are synchronous - no async/await needed.

```python
from services.database_service import db_service

# Create a source
source = db_service.create_source(
    user_id="...",
    source_type="pdf",
    name="document.pdf",
    original_name="document.pdf"
)
```

### Testing

Test endpoints with curl:
```bash
# Health check
curl http://localhost:5000/api/health

# Upload (requires auth token)
curl -X POST http://localhost:5000/api/upload \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "file=@test.pdf" \
  -F "type=pdf"
```

## Troubleshooting

### Database Connection Issues
- Verify PostgreSQL is running: `pg_isready`
- Check DATABASE_URL format: `postgresql://postgres:YOUR_PASSWORD@localhost:5432/jarvis`
- Ensure database exists: `psql -l | grep jarvis`
- Test connection: `psql -U postgres -d jarvis -h localhost -p 5432`

### Milvus Connection Issues
- Verify Milvus is running: `docker ps | grep milvus`
- Check MILVUS_HOST and MILVUS_PORT

### Table Creation
If tables don't exist, run:
```python
from models import init_db
init_db()
```
