import os
from typing import Optional, List, Dict, Any
from datetime import datetime
import json
from models import SessionLocal, User, Source, Chunk, Citation, Task, Subtask, Schedule, ScheduleItem, Note, Conversation, ConversationMessage, UserPreference, Entity, EntityRelationship, EntityMention

class DatabaseService:
    def __init__(self):
        self.session = None
        self._connected = False
    
    def get_session(self):
        """Get or create database session"""
        if not self.session:
            self.session = SessionLocal()
            self._connected = True
        return self.session
    
    def close_session(self):
        """Close database session"""
        if self.session:
            self.session.close()
            self.session = None
            self._connected = False
    
    # User operations
    def get_or_create_user(self, google_id: str, email: str, name: Optional[str] = None, picture: Optional[str] = None):
        """Get existing user or create new one"""
        db = self.get_session()
        try:
            user = db.query(User).filter(User.googleId == google_id).first()
            if not user:
                user = User(googleId=google_id, email=email, name=name, picture=picture)
                db.add(user)
                db.commit()
                db.refresh(user)
            return user
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_by_id(self, user_id: str):
        """Get user by ID"""
        db = self.get_session()
        return db.query(User).filter(User.id == user_id).first()
    
    # Source operations
    def create_source(self, user_id: str, source_type: str, name: str, original_name: str, 
                     content: Optional[str] = None, url: Optional[str] = None,
                     file_size: Optional[int] = None, mime_type: Optional[str] = None,
                     status: str = "uploading"):
        """Create a new source"""
        db = self.get_session()
        try:
            source = Source(
                userId=user_id,
                type=source_type,
                name=name,
                originalName=original_name,
                content=content,
                url=url,
                fileSize=file_size,
                mimeType=mime_type,
                status=status
            )
            db.add(source)
            db.commit()
            db.refresh(source)
            return source
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_sources(self, user_id: str):
        """Get all sources for a user"""
        db = self.get_session()
        return db.query(Source).filter(Source.userId == user_id).order_by(Source.createdAt.desc()).all()
    
    def get_source_by_id(self, source_id: str, user_id: str):
        """Get source by ID (with user check)"""
        db = self.get_session()
        return db.query(Source).filter(Source.id == source_id, Source.userId == user_id).first()
    
    def update_source_status(self, source_id: str, status: str, vector_db_stored: bool = False):
        """Update source processing status"""
        db = self.get_session()
        try:
            source = db.query(Source).filter(Source.id == source_id).first()
            if source:
                source.status = status
                source.vectorDbStored = "true" if vector_db_stored else "false"
                db.commit()
                db.refresh(source)
            return source
        except Exception as e:
            db.rollback()
            raise e
    
    # Chunk operations (for citations)
    def create_chunks(self, source_id: str, user_id: str, chunks_data: List[Dict[str, Any]]):
        """Create multiple chunks for a source"""
        db = self.get_session()
        chunks = []
        try:
            for idx, chunk_data in enumerate(chunks_data):
                chunk = Chunk(
                    sourceId=source_id,
                    userId=user_id,
                    chunkIndex=idx,
                    text=chunk_data["text"],
                    startChar=chunk_data.get("start_char"),
                    endChar=chunk_data.get("end_char"),
                    chunk_metadata=chunk_data.get("metadata")
                )
                db.add(chunk)
                chunks.append(chunk)
            db.commit()
            for chunk in chunks:
                db.refresh(chunk)
            return chunks
        except Exception as e:
            db.rollback()
            raise e
    
    def get_chunk_by_id(self, chunk_id: str):
        """Get chunk by ID for citation"""
        db = self.get_session()
        return db.query(Chunk).filter(Chunk.id == chunk_id).first()
    
    def get_chunks_by_ids(self, chunk_ids: List[str]):
        """Get chunks by IDs (for citation retrieval)"""
        db = self.get_session()
        return db.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
    
    def get_chunks_by_milvus_ids(self, milvus_ids: List[int]):
        """Get chunks by Milvus IDs (for citation retrieval)"""
        db = self.get_session()
        return db.query(Chunk).filter(Chunk.milvusId.in_(milvus_ids)).all()
    
    def update_chunk_milvus_id(self, chunk_id: str, milvus_id: int):
        """Link chunk to Milvus vector ID"""
        db = self.get_session()
        try:
            chunk = db.query(Chunk).filter(Chunk.id == chunk_id).first()
            if chunk:
                chunk.milvusId = milvus_id
                db.commit()
                db.refresh(chunk)
            return chunk
        except Exception as e:
            db.rollback()
            raise e
    
    # Citation operations
    def create_citation(self, source_id: str, chunk_id: str, query: str, score: Optional[float] = None, message_id: Optional[str] = None):
        """Create a citation record"""
        db = self.get_session()
        try:
            citation = Citation(
                sourceId=source_id,
                chunkId=chunk_id,
                query=query,
                score=score,
                messageId=message_id
            )
            db.add(citation)
            db.commit()
            db.refresh(citation)
            return citation
        except Exception as e:
            db.rollback()
            raise e
    
    # Task operations
    def create_task(self, user_id: str, title: str, description: Optional[str] = None,
                   status: str = "pending", priority: str = "medium", due_date: Optional[datetime] = None,
                   source_id: Optional[str] = None, estimated_duration: Optional[float] = None):
        """Create a new task"""
        db = self.get_session()
        try:
            task = Task(
                userId=user_id,
                title=title,
                description=description,
                status=status,
                priority=priority,
                dueDate=due_date,
                sourceId=source_id,
                estimatedDurationHours=estimated_duration
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            return task
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_tasks(self, user_id: str, status: Optional[str] = None):
        """Get tasks for a user"""
        db = self.get_session()
        query = db.query(Task).filter(Task.userId == user_id)
        if status:
            query = query.filter(Task.status == status)
        return query.order_by(Task.createdAt.desc()).all()
    
    def update_task(self, task_id: str, user_id: str, **kwargs):
        """Update a task"""
        db = self.get_session()
        try:
            task = db.query(Task).filter(Task.id == task_id, Task.userId == user_id).first()
            if task:
                for key, value in kwargs.items():
                    setattr(task, key, value)
                db.commit()
                db.refresh(task)
            return task
        except Exception as e:
            db.rollback()
            raise e
    
    # Schedule operations
    def create_schedule(self, user_id: str, title: str, start_time: datetime,
                       end_time: Optional[datetime] = None, all_day: bool = False,
                       description: Optional[str] = None, color: Optional[str] = None):
        """Create a schedule event"""
        db = self.get_session()
        try:
            schedule = Schedule(
                userId=user_id,
                title=title,
                description=description,
                startTime=start_time,
                endTime=end_time,
                allDay="true" if all_day else "false",
                color=color
            )
            db.add(schedule)
            db.commit()
            db.refresh(schedule)
            return schedule
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_schedules(self, user_id: str, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None):
        """Get schedules for a user"""
        db = self.get_session()
        query = db.query(Schedule).filter(Schedule.userId == user_id)
        if start_date and end_date:
            query = query.filter(Schedule.startTime >= start_date, Schedule.startTime <= end_date)
        elif start_date:
            query = query.filter(Schedule.startTime >= start_date)
        return query.order_by(Schedule.startTime.asc()).all()
    
    # Note operations
    def create_note(self, user_id: str, title: str, content: str, tags: List[str] = None,
                   source_id: Optional[str] = None, is_pinned: bool = False):
        """Create a note"""
        db = self.get_session()
        try:
            # Convert tags list to JSON string
            tags_json = json.dumps(tags) if tags else None
            note = Note(
                userId=user_id,
                title=title,
                content=content,
                tags=tags_json,
                sourceId=source_id,
                isPinned="true" if is_pinned else "false"
            )
            db.add(note)
            db.commit()
            db.refresh(note)
            return note
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_notes(self, user_id: str, pinned_only: bool = False):
        """Get notes for a user"""
        db = self.get_session()
        query = db.query(Note).filter(Note.userId == user_id)
        if pinned_only:
            query = query.filter(Note.isPinned == "true")
        return query.order_by(Note.isPinned.desc(), Note.createdAt.desc()).all()
    
    # Conversation operations (Agentic Memory)
    def create_conversation(self, user_id: str, title: Optional[str] = None):
        """Create a new conversation"""
        if not title:
            title = f"Conversation {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        db = self.get_session()
        try:
            conversation = Conversation(userId=user_id, title=title)
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
            return conversation
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_conversations(self, user_id: str, limit: int = 50):
        """Get all conversations for a user"""
        db = self.get_session()
        return db.query(Conversation).filter(Conversation.userId == user_id).order_by(Conversation.updatedAt.desc()).limit(limit).all()
    
    def get_conversation_by_id(self, conversation_id: str, user_id: str):
        """Get conversation by ID (with user check)"""
        db = self.get_session()
        return db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.userId == user_id).first()
    
    def create_conversation_message(
        self, 
        conversation_id: str,
        role: str,
        content: str,
        citations: Optional[List[Dict]] = None,
        metadata: Optional[Dict] = None
    ):
        """Create a conversation message"""
        db = self.get_session()
        try:
            message = ConversationMessage(
                conversationId=conversation_id,
                role=role,
                content=content,
                citations=json.dumps(citations) if citations else None,
                message_metadata=json.dumps(metadata) if metadata else None
            )
            db.add(message)
            db.commit()
            db.refresh(message)
            return message
        except Exception as e:
            db.rollback()
            raise e
    
    def get_conversation_messages(self, conversation_id: str, limit: int = 50):
        """Get messages for a conversation"""
        db = self.get_session()
        return db.query(ConversationMessage).filter(ConversationMessage.conversationId == conversation_id).order_by(ConversationMessage.createdAt.asc()).limit(limit).all()
    
    def update_conversation_title(self, conversation_id: str, title: str):
        """Update conversation title"""
        db = self.get_session()
        try:
            conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
            if conversation:
                conversation.title = title
                db.commit()
                db.refresh(conversation)
            return conversation
        except Exception as e:
            db.rollback()
            raise e
    
    # User preferences operations (Agentic Memory)
    def get_user_preferences(self, user_id: str):
        """Get user preferences"""
        db = self.get_session()
        return db.query(UserPreference).filter(UserPreference.userId == user_id).first()
    
    def upsert_user_preferences(self, user_id: str, preferences: Dict[str, Any]):
        """Create or update user preferences"""
        db = self.get_session()
        try:
            user_pref = db.query(UserPreference).filter(UserPreference.userId == user_id).first()
            if user_pref:
                user_pref.preferences = json.dumps(preferences)
                db.commit()
                db.refresh(user_pref)
            else:
                user_pref = UserPreference(userId=user_id, preferences=json.dumps(preferences))
                db.add(user_pref)
                db.commit()
                db.refresh(user_pref)
            return user_pref
        except Exception as e:
            db.rollback()
            raise e
    
    # Entity operations (Knowledge Graph for Agentic Memory)
    def create_entity(
        self,
        user_id: str,
        name: str,
        entity_type: str,
        description: Optional[str] = None,
        metadata: Optional[Dict] = None
    ):
        """Create or update entity"""
        db = self.get_session()
        try:
            existing = db.query(Entity).filter(
                Entity.userId == user_id,
                Entity.name == name,
                Entity.type == entity_type
            ).first()
            
            if existing:
                if description is not None:
                    existing.description = description
                if metadata is not None:
                    existing.entity_metadata = json.dumps(metadata)
                db.commit()
                db.refresh(existing)
                return existing
            else:
                entity = Entity(
                    userId=user_id,
                    name=name,
                    type=entity_type,
                    description=description,
                    entity_metadata=json.dumps(metadata) if metadata else None
                )
                db.add(entity)
                db.commit()
                db.refresh(entity)
                return entity
        except Exception as e:
            db.rollback()
            raise e
    
    def get_user_entities(self, user_id: str, entity_type: Optional[str] = None):
        """Get entities for a user"""
        db = self.get_session()
        query = db.query(Entity).filter(Entity.userId == user_id)
        if entity_type:
            query = query.filter(Entity.type == entity_type)
        return query.order_by(Entity.updatedAt.desc()).all()
    
    def create_entity_relationship(
        self,
        from_entity_id: str,
        to_entity_id: str,
        relationship_type: str,
        strength: Optional[float] = None,
        metadata: Optional[Dict] = None
    ):
        """Create or update entity relationship"""
        db = self.get_session()
        try:
            existing = db.query(EntityRelationship).filter(
                EntityRelationship.fromEntityId == from_entity_id,
                EntityRelationship.toEntityId == to_entity_id,
                EntityRelationship.relationshipType == relationship_type
            ).first()
            
            if existing:
                if strength is not None:
                    existing.strength = strength
                if metadata is not None:
                    existing.relationship_metadata = json.dumps(metadata)
                db.commit()
                db.refresh(existing)
                return existing
            else:
                relationship = EntityRelationship(
                    fromEntityId=from_entity_id,
                    toEntityId=to_entity_id,
                    relationshipType=relationship_type,
                    strength=strength or 1.0,
                    relationship_metadata=json.dumps(metadata) if metadata else None
                )
                db.add(relationship)
                db.commit()
                db.refresh(relationship)
                return relationship
        except Exception as e:
            db.rollback()
            raise e
    
    def create_entity_mention(
        self,
        entity_id: str,
        source_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        chunk_id: Optional[str] = None,
        context: Optional[str] = None
    ):
        """Create an entity mention"""
        db = self.get_session()
        try:
            mention = EntityMention(
                entityId=entity_id,
                sourceId=source_id,
                conversationId=conversation_id,
                chunkId=chunk_id,
                context=context
            )
            db.add(mention)
            db.commit()
            db.refresh(mention)
            return mention
        except Exception as e:
            db.rollback()
            raise e
    
    def get_entity_relationships(self, entity_id: str):
        """Get all relationships for an entity"""
        db = self.get_session()
        return db.query(EntityRelationship).filter(
            (EntityRelationship.fromEntityId == entity_id) | (EntityRelationship.toEntityId == entity_id)
        ).all()

# Global database service instance
db_service = DatabaseService()
