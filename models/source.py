from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Source(Base):
    __tablename__ = "sources"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    userId = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String, nullable=False)  # "pdf", "image", "text", "url"
    name = Column(String, nullable=False)
    originalName = Column(String, nullable=False)
    content = Column(Text, nullable=True)  # Full original content
    url = Column(String, nullable=True)  # For URL sources
    fileSize = Column(Integer, nullable=True)  # In bytes
    mimeType = Column(String, nullable=True)
    status = Column(String, default="processing")  # "processing", "completed", "failed"
    vectorDbStored = Column(String, default="false")  # Using String for compatibility
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="sources")
    chunks = relationship("Chunk", back_populates="source", cascade="all, delete-orphan")
    citations = relationship("Citation", back_populates="source", cascade="all, delete-orphan")
    entityMentions = relationship("EntityMention", back_populates="source", cascade="all, delete-orphan")
