from sqlalchemy import Column, String, Float, DateTime, Text, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    userId = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False, index=True)  # "person", "topic", "concept", etc.
    description = Column(Text, nullable=True)
    entity_metadata = Column('metadata', JSON, nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="entities")
    mentions = relationship("EntityMention", back_populates="entity", cascade="all, delete-orphan")
    relationshipsFrom = relationship("EntityRelationship", foreign_keys="EntityRelationship.fromEntityId", back_populates="fromEntity", cascade="all, delete-orphan")
    relationshipsTo = relationship("EntityRelationship", foreign_keys="EntityRelationship.toEntityId", back_populates="toEntity", cascade="all, delete-orphan")
    

class EntityRelationship(Base):
    __tablename__ = "entity_relationships"
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    fromEntityId = Column(String, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True)
    toEntityId = Column(String, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True)
    relationshipType = Column(String, nullable=False)
    strength = Column(Float, default=1.0)
    relationship_metadata = Column('metadata', JSON, nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    fromEntity = relationship("Entity", foreign_keys=[fromEntityId], back_populates="relationshipsFrom")
    toEntity = relationship("Entity", foreign_keys=[toEntityId], back_populates="relationshipsTo")
    
    __table_args__ = (
        UniqueConstraint('fromEntityId', 'toEntityId', 'relationshipType', name='uq_entity_relationship'),
        {'extend_existing': True}
    )

class EntityMention(Base):
    __tablename__ = "entity_mentions"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    entityId = Column(String, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True)
    sourceId = Column(String, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True)
    conversationId = Column(String, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True)
    chunkId = Column(String, ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True, index=True)
    context = Column(Text, nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    entity = relationship("Entity", back_populates="mentions")
    source = relationship("Source", back_populates="entityMentions")
    conversation = relationship("Conversation", back_populates="entityMentions")
    chunk = relationship("Chunk", back_populates="entityMentions")
