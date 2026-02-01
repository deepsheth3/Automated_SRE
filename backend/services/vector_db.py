"""
Vector database service for incident resolution storage and retrieval.

Uses ChromaDB for semantic search over historical incident resolutions.
"""

import logging
import os
import uuid
from typing import Dict, Any

import chromadb

logger = logging.getLogger(__name__)


class VectorDBService:
    """
    Service for storing and retrieving incident resolutions using vector embeddings.
    
    Uses ChromaDB's built-in embedding function for semantic similarity search.
    Supports both HTTP client (production) and ephemeral client (testing).
    """
    
    COLLECTION_NAME = "incident_resolutions"
    
    def __init__(self):
        chroma_host = os.getenv("CHROMA_HOST", "localhost")
        chroma_port = int(os.getenv("CHROMA_PORT", "8000"))
        
        try:
            self.client = chromadb.HttpClient(host=chroma_host, port=chroma_port)
            logger.info(f"Connected to ChromaDB at {chroma_host}:{chroma_port}")
        except Exception as e:
            logger.warning(f"ChromaDB connection failed: {e}. Using ephemeral client.")
            self.client = chromadb.EphemeralClient()
        
        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME
        )
    
    def search_similar_incidents(
        self,
        stack_trace: str,
        limit: int = 3
    ) -> Dict[str, Any]:
        """
        Query the vector database for similar past incidents.
        
        Args:
            stack_trace: The error stack trace to search for.
            limit: Maximum number of results to return.
            
        Returns:
            Dictionary containing matching documents, distances, and metadata.
        """
        results = self.collection.query(
            query_texts=[stack_trace],
            n_results=limit
        )
        return results
    
    def learn_resolution(
        self,
        stack_trace: str,
        resolution: str,
        incident_id: str
    ) -> None:
        """
        Store a new incident resolution for future retrieval.
        
        Args:
            stack_trace: The error stack trace that was resolved.
            resolution: The resolution that fixed the issue.
            incident_id: Original incident identifier for traceability.
        """
        doc_id = str(uuid.uuid4())
        
        self.collection.add(
            documents=[stack_trace],
            metadatas=[{
                "resolution": resolution,
                "incident_id": incident_id
            }],
            ids=[doc_id]
        )
        
        logger.info(f"Indexed resolution for incident {incident_id}")
