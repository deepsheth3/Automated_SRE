"""
Background worker for processing incidents from Redis queue.

This worker listens on the incident queue, processes each incident
using the Neubird agent, and publishes updates via Redis pub/sub.
"""

import asyncio
import json
import logging
import os

from dotenv import load_dotenv
from redis.asyncio import Redis

from services.rca_agent import NeubirdAgent

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

REDIS_URL = f"redis://{os.getenv('REDIS_HOST', 'localhost')}:{os.getenv('REDIS_PORT', '6379')}"


async def run_worker():
    """
    Main worker loop that processes incidents from the queue.
    """
    logger.info("Neubird Agent worker started - awaiting incidents")
    redis = Redis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)

    while True:
        try:
            result = await redis.blpop("incident_queue", timeout=5)
            if result:
                _, data = result
                incident = json.loads(data)
                incident_id = incident.get("id", "unknown")
                
                logger.info(f"Processing incident: {incident_id}")
                
                try:
                    agent = NeubirdAgent(
                        incident_id=incident_id,
                        redis_client=redis
                    )
                    await agent.run(incident)
                    logger.info(f"Incident {incident_id} resolved")
                except Exception as e:
                    logger.exception(f"Agent error for {incident_id}: {e}")
                    
        except asyncio.CancelledError:
            logger.info("Worker shutdown requested")
            break
        except Exception as e:
            logger.exception(f"Worker error: {e}")
            await asyncio.sleep(1)
    
    await redis.close()


if __name__ == "__main__":
    asyncio.run(run_worker())
