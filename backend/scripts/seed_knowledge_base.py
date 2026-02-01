#!/usr/bin/env python3
"""
Knowledge Base Seeding Script.

Usage:
    # From Jira
    python seed_knowledge_base.py --source jira --project PROD --labels incident,production
    
    # From CSV
    python seed_knowledge_base.py --source csv --file incidents.csv
    
    # From JSON
    python seed_knowledge_base.py --source json --file incidents.json

Environment variables (for Jira):
    JIRA_SERVER: Jira server URL
    JIRA_EMAIL: User email
    JIRA_API_TOKEN: API token
"""

import argparse
import logging
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.vector_db import VectorDBService
from services.jira_connector import JiraConnector, KnowledgeBaseSeeder, JIRA_AVAILABLE

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(
        description="Seed the knowledge base with historical incident data"
    )
    
    parser.add_argument(
        "--source",
        choices=["jira", "csv", "json"],
        required=True,
        help="Data source for seeding"
    )
    
    parser.add_argument(
        "--project",
        help="Jira project key (e.g., PROD)"
    )
    
    parser.add_argument(
        "--labels",
        help="Comma-separated labels to filter (e.g., incident,production)"
    )
    
    parser.add_argument(
        "--file",
        help="Path to CSV or JSON file"
    )
    
    parser.add_argument(
        "--max-tickets",
        type=int,
        default=1000,
        help="Maximum tickets to import from Jira"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be done without making changes"
    )
    
    args = parser.parse_args()
    
    # Initialize vector database
    logger.info("Initializing vector database connection...")
    try:
        vector_db = VectorDBService()
    except Exception as e:
        logger.error(f"Failed to connect to vector database: {e}")
        sys.exit(1)
    
    # Initialize seeder
    jira_connector = None
    
    if args.source == "jira":
        if not JIRA_AVAILABLE:
            logger.error("Jira package not installed. Run: pip install jira")
            sys.exit(1)
        
        try:
            jira_connector = JiraConnector()
        except Exception as e:
            logger.error(f"Failed to connect to Jira: {e}")
            sys.exit(1)
    
    seeder = KnowledgeBaseSeeder(vector_db, jira_connector)
    
    # Run seeding
    if args.dry_run:
        logger.info("DRY RUN - No changes will be made")
    
    try:
        if args.source == "jira":
            labels = args.labels.split(",") if args.labels else None
            
            if args.dry_run:
                tickets = jira_connector.fetch_resolved_incidents(
                    project_key=args.project,
                    labels=labels,
                    max_results=min(10, args.max_tickets)
                )
                logger.info(f"Would import {len(tickets)} tickets (showing first 10)")
                for t in tickets[:5]:
                    logger.info(f"  - {t.key}: {t.summary[:50]}...")
            else:
                result = seeder.seed_from_jira(
                    project_key=args.project,
                    labels=labels,
                    max_tickets=args.max_tickets
                )
                logger.info(f"Seeding complete: {result}")
        
        elif args.source == "csv":
            if not args.file:
                logger.error("--file required for CSV source")
                sys.exit(1)
            
            result = seeder.seed_from_csv(args.file)
            logger.info(f"Seeding complete: {result}")
        
        elif args.source == "json":
            if not args.file:
                logger.error("--file required for JSON source")
                sys.exit(1)
            
            result = seeder.seed_from_json(args.file)
            logger.info(f"Seeding complete: {result}")
    
    except Exception as e:
        logger.exception(f"Seeding failed: {e}")
        sys.exit(1)
    
    logger.info("Done!")


if __name__ == "__main__":
    main()
