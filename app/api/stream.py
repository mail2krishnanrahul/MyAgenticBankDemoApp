"""Server-Sent Events endpoint for real-time agent activity streaming."""
import asyncio
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from app.core.event_bus import event_bus

router = APIRouter()


@router.get("/stream")
async def event_stream():
    """Live SSE stream of all agent events across all workflows."""
    queue = event_bus.subscribe()

    async def generator():
        try:
            # Send recent history first so the dashboard isn't empty on load
            for event in event_bus.get_recent(20):
                yield event.to_sse()

            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield event.to_sse()
                except asyncio.TimeoutError:
                    yield "data: {\"event_type\": \"heartbeat\"}\n\n"
        finally:
            event_bus.unsubscribe(queue)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
