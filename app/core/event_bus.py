"""In-memory async event bus for inter-agent communication and live dashboard streaming."""
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List
import uuid


@dataclass
class AgentEvent:
    event_type: str          # agent.started, agent.completed, agent.escalated, workflow.started, etc.
    workflow_run_id: str
    agent_name: str
    agent_layer: str
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    data: Dict[str, Any] = field(default_factory=dict)

    def to_sse(self) -> str:
        """Format as Server-Sent Event string."""
        import json
        payload = {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "workflow_run_id": self.workflow_run_id,
            "agent_name": self.agent_name,
            "agent_layer": self.agent_layer,
            "timestamp": self.timestamp,
            "data": self.data,
        }
        return f"data: {json.dumps(payload)}\n\n"


class EventBus:
    """Simple asyncio pub/sub event bus. Subscribers receive a copy of each event."""

    def __init__(self):
        self._subscribers: List[asyncio.Queue] = []
        self._history: List[AgentEvent] = []
        self._max_history = 200

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue):
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def publish(self, event: AgentEvent):
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        dead = []
        for queue in self._subscribers:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                dead.append(queue)
        for q in dead:
            self.unsubscribe(q)

    def get_recent(self, limit: int = 50) -> List[AgentEvent]:
        return list(reversed(self._history[-limit:]))


# Global singleton
event_bus = EventBus()
