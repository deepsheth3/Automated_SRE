"""
Production API server for Neubird Agent RCA.

This module provides the FastAPI server that exposes endpoints for
incident submission and real-time SSE streaming of agent updates.
Requires Redis for pub/sub and work queue management.
"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Dict, Any

from dotenv import load_dotenv
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from redis import asyncio as aioredis
from sse_starlette.sse import EventSourceResponse

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

REDIS_URL = f"redis://{os.getenv('REDIS_HOST', 'localhost')}:{os.getenv('REDIS_PORT', '6379')}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Neubird Agent API starting")
    yield
    logger.info("Neubird Agent API shutting down")


app = FastAPI(
    title="Neubird Agent API",
    description="Autonomous Root Cause Analysis for Incident Resolution",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


async def get_redis():
    """Dependency for Redis connection."""
    redis = aioredis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)
    try:
        yield redis
    finally:
        await redis.close()


@app.get("/health")
async def health_check() -> Dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy", "service": "neubird-agent"}


@app.post("/api/v1/incidents")
async def create_incident(
    incident: Dict[str, Any],
    redis=Depends(get_redis)
) -> Dict[str, Any]:
    """
    Submit a new incident for analysis.
    
    The incident is queued for processing by the worker service.
    Connect to the SSE endpoint to receive real-time updates.
    """
    incident_id = incident.get("id", f"inc_{os.urandom(4).hex()}")
    incident["id"] = incident_id
    
    await redis.rpush("incident_queue", json.dumps(incident))
    
    await redis.publish(
        f"incident:{incident_id}",
        json.dumps({
            "type": "status",
            "step": "queued",
            "message": "Incident queued for analysis"
        })
    )
    
    logger.info(f"Incident {incident_id} queued")
    return {"incident_id": incident_id, "status": "queued"}


@app.get("/api/v1/stream/{incident_id}")
async def stream_updates(
    incident_id: str,
    redis=Depends(get_redis)
) -> EventSourceResponse:
    """
    Server-Sent Events endpoint for real-time incident updates.
    
    Clients should connect after creating an incident to receive
    analysis progress and resolution updates.
    """
    async def event_generator():
        pubsub = redis.pubsub()
        channel = f"incident:{incident_id}"
        await pubsub.subscribe(channel)
        
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    yield {"data": message["data"]}
        except asyncio.CancelledError:
            logger.debug(f"Client disconnected from {incident_id}")
        finally:
            await pubsub.unsubscribe(channel)
    
    return EventSourceResponse(event_generator())
