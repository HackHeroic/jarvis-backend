import os
from typing import List, Dict, Any, Optional
from datetime import datetime
import json
from services.database_service import db_service

try:
    from langchain.memory import ConversationBufferMemory, ConversationSummaryMemory
    from langchain.memory.entity import ConversationEntityMemory
    from langchain.schema import BaseMessage, HumanMessage, AIMessage
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    print("Warning: LangChain not installed. Memory features will be limited.")
    ConversationBufferMemory = None
    ConversationSummaryMemory = None
    ConversationEntityMemory = None

class MemoryService:
    """
    Agentic Memory Service
    - Manages conversation history (persistent)
    - Manages user preferences
    - Manages entity extraction and relationships (knowledge graph)
    - Integrates with LangChain for memory orchestration
    """
    
    def __init__(self):
        self.buffer_memory = None
        self.entity_memory = None
        if LANGCHAIN_AVAILABLE:
            try:
                self.buffer_memory = ConversationBufferMemory(return_messages=True)
                # Entity memory requires LLM, will be initialized when needed
            except Exception as e:
                print(f"Warning: Could not initialize LangChain memory: {e}")
    
    def get_or_create_conversation(
        self, 
        user_id: str, 
        conversation_id: Optional[str] = None,
        title: Optional[str] = None
    ) -> str:
        """
        Get existing conversation or create new one
        Returns conversation_id
        """
        if conversation_id:
            # Verify conversation belongs to user
            conv = db_service.get_conversation_by_id(conversation_id, user_id)
            if conv:
                return conversation_id
        
        # Create new conversation
        conv = db_service.create_conversation(user_id, title)
        return conv.id
    
    def save_conversation_message(
        self, 
        conversation_id: str,
        role: str,
        content: str,
        citations: Optional[List[Dict]] = None,
        metadata: Optional[Dict] = None
    ):
        """Save a message to conversation history"""
        return db_service.create_conversation_message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            citations=citations,
            metadata=metadata
        )
    
    def get_conversation_history(
        self, 
        conversation_id: str, 
        limit: int = 50
    ) -> List[Dict[str, str]]:
        """
        Get conversation history for RAG context
        Returns list of {role, content} dicts
        """
        messages = db_service.get_conversation_messages(conversation_id, limit)
        result = []
        for msg in messages:
            result.append({
                "role": msg.role,
                "content": msg.content
            })
        return result
    
    def get_user_conversations(self, user_id: str, limit: int = 50):
        """Get all conversations for a user"""
        return db_service.get_user_conversations(user_id, limit)
    
    def get_user_preferences(self, user_id: str) -> Dict[str, Any]:
        """Get user preferences"""
        prefs = db_service.get_user_preferences(user_id)
        if prefs and prefs.preferences:
            if isinstance(prefs.preferences, str):
                return json.loads(prefs.preferences)
            return prefs.preferences
        return {}
    
    def update_user_preferences(
        self, 
        user_id: str, 
        preferences: Dict[str, Any]
    ):
        """Update user preferences"""
        return db_service.upsert_user_preferences(user_id, preferences)
    
    def extract_and_store_entities(
        self,
        user_id: str,
        text: str,
        source_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        chunk_id: Optional[str] = None,
        llm_client=None
    ):
        """
        Extract entities from text and store relationships
        Uses LLM to extract entities if available, otherwise uses simple keyword extraction
        """
        if not llm_client:
            # Simple keyword-based extraction (fallback)
            # In production, use proper NER or LLM-based extraction
            return []
        
        try:
            # Use LLM to extract entities
            prompt = f"""Extract entities from the following text. Return a JSON array of entities with:
            - name: entity name
            - type: one of ["person", "topic", "concept", "task", "subject", "location", "organization"]
            - description: brief description
            
            Text: {text[:1000]}  # Limit text for prompt
            
            Return only valid JSON array."""
            
            # This would use your LLM client
            # For now, return empty list - implement with your LLM
            entities = []
            
            # Store entities and create mentions
            for entity_data in entities:
                entity = db_service.create_entity(
                    user_id=user_id,
                    name=entity_data["name"],
                    entity_type=entity_data["type"],
                    description=entity_data.get("description")
                )
                
                # Create mention
                db_service.create_entity_mention(
                    entity_id=entity.id,
                    source_id=source_id,
                    conversation_id=conversation_id,
                    chunk_id=chunk_id,
                    context=text[:500]  # First 500 chars as context
                )
            
            return entities
        except Exception as e:
            print(f"Warning: Entity extraction failed: {e}")
            return []
    
    def get_related_entities(
        self,
        user_id: str,
        entity_name: str,
        entity_type: Optional[str] = None
    ):
        """Get entities related to a given entity"""
        # Find the entity
        entities = db_service.get_user_entities(user_id, entity_type)
        target_entity = next((e for e in entities if e.name == entity_name), None)
        
        if not target_entity:
            return []
        
        # Get relationships
        relationships = db_service.get_entity_relationships(target_entity.id)
        
        # Build related entities list
        related = []
        for rel in relationships:
            related_entity_id = rel.toEntityId if rel.fromEntityId == target_entity.id else rel.fromEntityId
            # Would need to fetch entity details here
            related.append({
                "relationship_type": rel.relationshipType,
                "strength": rel.strength
            })
        
        return related
    
    def format_history_for_llm(self, history: List[Dict[str, str]], max_messages: int = 10) -> str:
        """
        Format conversation history for LLM prompt
        Takes last N messages to avoid token limits
        """
        recent_history = history[-max_messages:] if len(history) > max_messages else history
        formatted = []
        for msg in recent_history:
            role_label = "User" if msg["role"] == "user" else "Assistant"
            formatted.append(f"{role_label}: {msg['content']}")
        return "\n".join(formatted)

# Global memory service instance
memory_service = MemoryService()
