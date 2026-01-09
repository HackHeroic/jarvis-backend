from sqlalchemy import Column, String, Integer, BigInteger, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    sourceId = Column(String, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    userId = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chunkIndex = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    startChar = Column(Integer, nullable=True)
    endChar = Column(Integer, nullable=True)
    chunk_metadata = Column('metadata', JSON, nullable=True)
    milvusId = Column(BigInteger, nullable=True, unique=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    source = relationship("Source", back_populates="chunks")
    user = relationship("User", back_populates="chunks")
    citations = relationship("Citation", back_populates="chunk", cascade="all, delete-orphan")
    entityMentions = relationship("EntityMention", back_populates="chunk", cascade="all, delete-orphan")
    
