"""
Demo server for Neubird Agent RCA.

This module provides an in-memory demonstration of the Neubird agent
without requiring external Redis or ChromaDB instances. All components
are mocked for local development and testing.
"""

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Dict, List, Any

from dotenv import load_dotenv
load_dotenv()  # Load .env file BEFORE other imports

import chromadb
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from services.rca_agent import NeubirdAgent
from services.llm_service import get_llm_service
from services.vector_db import VectorDBService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class InMemoryPubSub:
    """
    In-memory pub/sub implementation for demo purposes.
    Replaces Redis pub/sub for local testing.
    """
    
    def __init__(self):
        self._listeners: Dict[str, List[asyncio.Queue]] = {}
    
    async def subscribe(self, channel: str) -> asyncio.Queue:
        """Subscribe to a channel and return a queue for receiving messages."""
        queue = asyncio.Queue()
        if channel not in self._listeners:
            self._listeners[channel] = []
        self._listeners[channel].append(queue)
        return queue
    
    async def publish(self, channel: str, message: str) -> None:
        """Publish a message to all subscribers of a channel."""
        if channel in self._listeners:
            for queue in self._listeners[channel]:
                await queue.put(message)


class MockRedisClient:
    """Mock Redis client that delegates to InMemoryPubSub."""
    
    def __init__(self, pubsub: InMemoryPubSub):
        self._pubsub = pubsub
    
    async def publish(self, channel: str, message: str) -> None:
        await self._pubsub.publish(channel, message)


class EphemeralVectorDBService(VectorDBService):
    """
    VectorDBService using ephemeral (in-memory) ChromaDB.
    Used for demo mode to avoid network I/O.
    """
    
    def __init__(self):
        logger.info("Initializing ephemeral vector database")
        self.client = chromadb.EphemeralClient()
        self.collection = self.client.get_or_create_collection(
            name="incident_resolutions"
        )


class DemoNeubirdAgent(NeubirdAgent):
    """
    Demo variant of NeubirdAgent that uses in-memory components.
    Bypasses network-dependent initialization.
    """
    
    def __init__(self, incident_id: str, redis_client: MockRedisClient, use_mock_llm: bool = False):
        # Manual initialization to avoid VectorDBService network calls
        self.incident_id = incident_id
        self.redis = redis_client
        self.vector_db = EphemeralVectorDBService()
        self.llm = get_llm_service(use_mock=use_mock_llm)
        self._start_time = None


# Global state
_pubsub = InMemoryPubSub()
_incident_queue: asyncio.Queue = None


def get_incident_queue() -> asyncio.Queue:
    """Get or create the incident processing queue."""
    global _incident_queue
    if _incident_queue is None:
        _incident_queue = asyncio.Queue()
    return _incident_queue


async def worker_loop() -> None:
    """
    Background worker that processes incidents from the queue.
    Runs continuously until shutdown.
    """
    logger.info("Worker started - awaiting incidents")
    redis_client = MockRedisClient(_pubsub)
    queue = get_incident_queue()
    
    while True:
        try:
            incident = await queue.get()
            incident_id = incident.get('id', 'unknown')
            logger.info(f"Processing incident: {incident_id}")
            
            try:
                agent = DemoNeubirdAgent(
                    incident_id=incident_id,
                    redis_client=redis_client
                )
                result = await agent.run(incident)
                logger.info(f"Incident {incident_id} resolved: {result.get('status')}")
            except Exception as e:
                logger.exception(f"Agent error for incident {incident_id}: {e}")
                
        except asyncio.CancelledError:
            logger.info("Worker shutdown requested")
            break
        except Exception as e:
            logger.exception(f"Worker loop error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup/shutdown."""
    logger.info("Application starting")
    get_incident_queue()
    worker_task = asyncio.create_task(worker_loop())
    
    yield
    
    logger.info("Application shutting down")
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass


# FastAPI application
app = FastAPI(
    title="Neubird Agent Demo",
    description="In-memory demonstration of the Neubird RCA Agent",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/v1/incidents")
async def create_incident(request: Request) -> Dict[str, Any]:
    """
    Submit a new incident for analysis.
    
    Request body should contain:
    - id (optional): Incident identifier
    - title: Incident title/summary
    - stack_trace: Error stack trace to analyze
    """
    try:
        incident = await request.json()
        incident_id = incident.get("id", str(uuid.uuid4()))
        incident["id"] = incident_id
        
        await get_incident_queue().put(incident)
        
        # Notify subscribers that incident is queued
        await _pubsub.publish(
            f"incident:{incident_id}",
            json.dumps({
                "type": "status",
                "step": "queued",
                "message": "Incident queued for analysis"
            })
        )
        
        logger.info(f"Incident {incident_id} queued")
        return {"status": "queued", "incident_id": incident_id}
        
    except Exception as e:
        logger.exception(f"Failed to create incident: {e}")
        return {"status": "error", "message": str(e)}


@app.get("/api/v1/stream/{incident_id}")
async def stream_updates(incident_id: str) -> EventSourceResponse:
    """
    Server-Sent Events endpoint for real-time incident updates.
    
    Clients should connect to this endpoint after creating an incident
    to receive analysis progress updates.
    """
    async def event_generator():
        channel = f"incident:{incident_id}"
        queue = await _pubsub.subscribe(channel)
        
        try:
            while True:
                data = await queue.get()
                yield {"data": data}
        except asyncio.CancelledError:
            logger.debug(f"SSE stream closed for {incident_id}")
    
    return EventSourceResponse(event_generator())


@app.get("/health")
async def health_check() -> Dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )
