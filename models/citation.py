from sqlalchemy import Column, String, Float, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Citation(Base):
    __tablename__ = "citations"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    sourceId = Column(String, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    chunkId = Column(String, ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True)
    query = Column(Text, nullable=False)
    score = Column(Float, nullable=True)
    messageId = Column(String, ForeignKey("conversation_messages.id", ondelete="SET NULL"), nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    source = relationship("Source", back_populates="citations")
    chunk = relationship("Chunk", back_populates="citations")
    message = relationship("ConversationMessage", back_populates="citationRefs")
