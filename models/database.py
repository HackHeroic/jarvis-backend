import os
from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

# Get DATABASE_URL, default to PostgreSQL
# Format: postgresql://postgres:YOUR_PASSWORD@localhost:5432/jarvis
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:madhav2004@localhost:5432/jarvis")

# For testing/notebooks, allow SQLite if PostgreSQL is not available
if os.getenv("USE_SQLITE_FOR_TESTING", "false").lower() == "true":
    DATABASE_URL = "sqlite:///./test_jarvis.db"
    print("ℹ️ Using SQLite for testing")

try:
    # Create engine with appropriate settings based on database type
    if DATABASE_URL.startswith("sqlite"):
        # SQLite doesn't support pool_size
        engine = create_engine(
            DATABASE_URL,
            connect_args={"check_same_thread": False},  # Needed for SQLite
            echo=False
        )
    else:
        # PostgreSQL settings
        engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,  # Verify connections before using
            pool_size=10,
            max_overflow=20,
            echo=False  # Set to True for SQL query logging
        )
        # Test the connection
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            db_info = DATABASE_URL.split('@')[1] if '@' in DATABASE_URL else 'connected'
            print(f"✅ Database connection successful: {db_info}")
        except Exception as conn_error:
            print(f"⚠️ Warning: Database connection test failed: {conn_error}")
            print(f"   Connection URL format: postgresql://postgres:YOUR_PASSWORD@localhost:5432/jarvis")
            print(f"   Make sure DATABASE_URL environment variable is set correctly with your PostgreSQL password")
except Exception as e:
    print(f"⚠️ Warning: Could not create database engine: {e}")
    print("   Database operations will be limited. Set DATABASE_URL environment variable.")
    print("   Format: postgresql://postgres:YOUR_PASSWORD@localhost:5432/jarvis")
    print("   For testing, set USE_SQLITE_FOR_TESTING=true")
    engine = None

# Create sessionmaker only if engine is available
if engine:
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
else:
    # Dummy sessionmaker for when database is not available
    SessionLocal = None

Base = declarative_base()

# Helper function to clear metadata for notebook reloads
def clear_metadata():
    """Clear Base metadata - useful for notebook development"""
    Base.metadata.clear()

def get_db():
    """Dependency for getting database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@contextmanager
def get_db_context():
    """Context manager for database session"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def init_db():
    """Initialize database - create all tables"""
    Base.metadata.create_all(bind=engine)
