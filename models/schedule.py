from sqlalchemy import Column, String, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    userId = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    startTime = Column(DateTime(timezone=True), nullable=False, index=True)
    endTime = Column(DateTime(timezone=True), nullable=True)
    allDay = Column(String, default="false")  # Using String for compatibility
    color = Column(String, nullable=True)
    recurring = Column(String, default="false")
    recurringRule = Column(String, nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="schedules")
    items = relationship("ScheduleItem", back_populates="schedule", cascade="all, delete-orphan")

class ScheduleItem(Base):
    __tablename__ = "schedule_items"
    __table_args__ = {'extend_existing': True}
    
    id = Column(String, primary_key=True, default=lambda: str(__import__('uuid').uuid4()))
    scheduleId = Column(String, ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    taskId = Column(String, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    startTime = Column(DateTime(timezone=True), nullable=False)
    endTime = Column(DateTime(timezone=True), nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    schedule = relationship("Schedule", back_populates="items")
    task = relationship("Task", back_populates="scheduleItems")
