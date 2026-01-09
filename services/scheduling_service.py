import os
import json
from typing import List, Dict, Any
from datetime import datetime, timedelta
import google.genai as genai
from langgraph.graph import StateGraph, END
from typing_extensions import TypedDict
from services.rag_service import RAGService

class SchedulingState(TypedDict):
    query: str
    tasks: List[Dict[str, Any]]
    schedule: List[Dict[str, Any]]
    current_date: str
    reasoning: str

class SchedulingService:
    def __init__(self):
        self.api_key = os.getenv("GOOGLE_API_KEY")
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.rag_service = RAGService()
        
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
        else:
            self.client = None
        
        # Build LangGraph workflow
        self.workflow = self._build_workflow()
    
    def _build_workflow(self) -> StateGraph:
        """Build LangGraph workflow for scheduling"""
        workflow = StateGraph(SchedulingState)
        
        workflow.add_node("extract_tasks", self._extract_tasks)
        workflow.add_node("schedule_tasks", self._schedule_tasks)
        workflow.add_node("adapt_schedule", self._adapt_schedule)
        
        workflow.set_entry_point("extract_tasks")
        workflow.add_edge("extract_tasks", "schedule_tasks")
        workflow.add_edge("schedule_tasks", END)
        
        return workflow.compile()
    
    def _extract_tasks(self, state: SchedulingState) -> SchedulingState:
        """Extract tasks from user query"""
        if not self.client:
            return state
        
        try:
            prompt = f"""Extract tasks from the following user request. Return a JSON array of tasks with:
- title: Task name
- description: Detailed description
- estimated_duration_hours: Estimated time to complete (number)
- priority: high/medium/low
- subtasks: Array of subtasks (optional, for complex tasks)

User request: {state['query']}

Return only valid JSON array, no other text."""
            
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt
            )
            tasks_json = response.text.strip()
            
            # Try to extract JSON from response
            if "```json" in tasks_json:
                tasks_json = tasks_json.split("```json")[1].split("```")[0].strip()
            elif "```" in tasks_json:
                tasks_json = tasks_json.split("```")[1].split("```")[0].strip()
            
            tasks = json.loads(tasks_json)
            # Ensure all tasks have required fields
            for task in tasks:
                if "subtasks" not in task:
                    task["subtasks"] = []
                if "estimated_duration_hours" not in task:
                    task["estimated_duration_hours"] = 1.0
            state["tasks"] = tasks
        except Exception as e:
            print(f"Error extracting tasks: {e}")
            state["tasks"] = []
        
        return state
    
    def _schedule_tasks(self, state: SchedulingState) -> SchedulingState:
        """Schedule tasks intelligently"""
        if not self.client or not state.get("tasks"):
            return state
        
        try:
            current_date = datetime.now()
            schedule = []
            
            prompt = f"""Given the following tasks, create a schedule. Consider:
1. Task priorities
2. Estimated durations
3. Reasonable spacing between tasks
4. Current date: {current_date.strftime('%Y-%m-%d')}

Tasks: {json.dumps(state['tasks'])}

For each task, provide:
- title: Task name
- start: ISO format datetime
- end: ISO format datetime (based on estimated_duration_hours)
- allDay: boolean
- color: hex color (use #ef4444 for high, #f59e0b for medium, #3b82f6 for low priority)
- extendedProps: object with description, priority, estimated_duration_hours, subtasks, and reasoning (brief explanation of why scheduled at this time)

Also provide a "reasoning" field explaining the overall scheduling strategy.

Return a JSON object with:
- "schedule": array of scheduled events
- "reasoning": string explaining the scheduling strategy

Return only valid JSON, no other text."""
            
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt
            )
            schedule_json = response.text.strip()
            
            # Try to extract JSON from response
            if "```json" in schedule_json:
                schedule_json = schedule_json.split("```json")[1].split("```")[0].strip()
            elif "```" in schedule_json:
                schedule_json = schedule_json.split("```")[1].split("```")[0].strip()
            
            result = json.loads(schedule_json)
            schedule = result.get("schedule", [])
            state["reasoning"] = result.get("reasoning", "Tasks scheduled based on priority and duration.")
            
            # Ensure all events have proper structure
            for i, event in enumerate(schedule):
                if "id" not in event:
                    event["id"] = f"task-{i}"
                # Find corresponding task to get full details
                task_idx = i if i < len(state["tasks"]) else 0
                task = state["tasks"][task_idx] if state["tasks"] else {}
                if "extendedProps" not in event:
                    event["extendedProps"] = {}
                event["extendedProps"].update({
                    "description": task.get("description", event.get("extendedProps", {}).get("description", "")),
                    "priority": task.get("priority", event.get("extendedProps", {}).get("priority", "medium")),
                    "estimated_duration_hours": task.get("estimated_duration_hours", 1.0),
                    "subtasks": task.get("subtasks", []),
                    "reasoning": event.get("extendedProps", {}).get("reasoning", "")
                })
            
            state["schedule"] = schedule
        except Exception as e:
            print(f"Error scheduling tasks: {e}")
            # Fallback: create simple schedule
            schedule = []
            current_date = datetime.now()
            state["reasoning"] = "Tasks scheduled sequentially with default durations."
            for i, task in enumerate(state.get("tasks", [])):
                start_date = current_date + timedelta(days=i)
                duration_hours = task.get("estimated_duration_hours", 1.0)
                end_date = start_date + timedelta(hours=duration_hours)
                priority = task.get("priority", "medium")
                color = "#ef4444" if priority == "high" else "#f59e0b" if priority == "medium" else "#3b82f6"
                schedule.append({
                    "id": f"task-{i}",
                    "title": task.get("title", "Task"),
                    "start": start_date.isoformat(),
                    "end": end_date.isoformat(),
                    "allDay": False,
                    "color": color,
                    "extendedProps": {
                        "description": task.get("description", ""),
                        "priority": priority,
                        "estimated_duration_hours": duration_hours,
                        "subtasks": task.get("subtasks", []),
                        "reasoning": f"Scheduled on {start_date.strftime('%Y-%m-%d')} based on priority and estimated duration."
                    }
                })
            state["schedule"] = schedule
        
        return state
    
    def _adapt_schedule(self, state: SchedulingState) -> SchedulingState:
        """Adapt schedule when tasks are missed"""
        # This would be called when a task is missed or delayed
        # For MVP, we'll keep it simple
        return state
    
    def extract_tasks_only(self, query: str) -> Dict[str, Any]:
        """Extract tasks without scheduling - for preview"""
        if not self.client:
            return {"tasks": [], "reasoning": ""}
        
        try:
            state = {
                "query": query,
                "tasks": [],
                "schedule": [],
                "current_date": datetime.now().isoformat(),
                "reasoning": ""
            }
            
            # Only run extraction step
            state = self._extract_tasks(state)
            return {
                "tasks": state.get("tasks", []),
                "reasoning": "Tasks extracted from your request. Review and confirm to schedule them."
            }
        except Exception as e:
            print(f"Error extracting tasks: {e}")
            return {"tasks": [], "reasoning": f"Error: {str(e)}"}
    
    def create_schedule(self, query: str, tasks: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Create schedule from user query or provided tasks"""
        if not self.client:
            return {"events": [], "reasoning": ""}
        
        try:
            state = {
                "query": query,
                "tasks": tasks if tasks else [],
                "schedule": [],
                "current_date": datetime.now().isoformat(),
                "reasoning": ""
            }
            
            # If tasks not provided, extract them first
            if not tasks:
                state = self._extract_tasks(state)
            
            # Then schedule them
            state = self._schedule_tasks(state)
            
            return {
                "events": state.get("schedule", []),
                "reasoning": state.get("reasoning", ""),
                "tasks": state.get("tasks", [])
            }
        except Exception as e:
            print(f"Error creating schedule: {e}")
            return {"events": [], "reasoning": f"Error: {str(e)}", "tasks": []}

