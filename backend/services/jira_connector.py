"""
Jira Integration for Knowledge Base Population.

This module provides integration with Jira to extract resolved incident
tickets and their solutions for populating the vector database on cold start.
"""

import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Dict, Any

logger = logging.getLogger(__name__)

# Note: Requires 'jira' package: pip install jira
try:
    from jira import JIRA
    JIRA_AVAILABLE = True
except ImportError:
    JIRA_AVAILABLE = False
    logger.warning("Jira package not installed. Run: pip install jira")


@dataclass
class IncidentTicket:
    """Parsed incident ticket data."""
    key: str
    summary: str
    stack_trace: Optional[str]
    resolution: Optional[str]
    created: datetime
    resolved: Optional[datetime]
    labels: List[str]
    priority: str


class JiraConnector:
    """
    Connector for Jira API to extract incident tickets.
    
    Supports both Jira Cloud and Jira Server/Data Center.
    """
    
    # Patterns to extract stack traces from ticket descriptions
    STACK_TRACE_PATTERNS = [
        r'```(?:error|stacktrace|exception|traceback)?\n?(.*?)```',  # Markdown code blocks
        r'Traceback \(most recent call last\):.*?(?=\n\n|\Z)',  # Python tracebacks
        r'at\s+[\w.$]+\([^)]+\)(?:\n\s+at\s+[\w.$]+\([^)]+\))+',  # Java stack traces
        r'Error:.*\n(?:\s+at\s+.*\n)+',  # JavaScript errors
        r'(?:Exception|Error):\s*.*(?:\n.*(?:File|at|in).*)+',  # Generic patterns
    ]
    
    # Patterns to extract resolutions from comments
    RESOLUTION_KEYWORDS = [
        'fixed by', 'resolved by', 'solution:', 'fix:', 'root cause:',
        'the issue was', 'we fixed this by', 'resolved:', 'workaround:'
    ]
    
    def __init__(
        self,
        server: str = None,
        email: str = None,
        api_token: str = None,
        use_basic_auth: bool = True
    ):
        """
        Initialize Jira connector.
        
        Args:
            server: Jira server URL (e.g., https://company.atlassian.net)
            email: User email for authentication
            api_token: API token for authentication
            use_basic_auth: Use basic auth (True for Cloud, False for OAuth)
        """
        if not JIRA_AVAILABLE:
            raise RuntimeError("Jira package not installed. Run: pip install jira")
        
        self.server = server or os.getenv("JIRA_SERVER")
        email = email or os.getenv("JIRA_EMAIL")
        api_token = api_token or os.getenv("JIRA_API_TOKEN")
        
        if not all([self.server, email, api_token]):
            raise ValueError(
                "Jira credentials not configured. Set JIRA_SERVER, "
                "JIRA_EMAIL, and JIRA_API_TOKEN environment variables."
            )
        
        try:
            if use_basic_auth:
                self.client = JIRA(
                    server=self.server,
                    basic_auth=(email, api_token)
                )
            else:
                # OAuth2 for Jira Server/Data Center
                self.client = JIRA(
                    server=self.server,
                    token_auth=api_token
                )
            logger.info(f"Connected to Jira: {self.server}")
        except Exception as e:
            logger.error(f"Failed to connect to Jira: {e}")
            raise
    
    def fetch_resolved_incidents(
        self,
        project_key: str = None,
        labels: List[str] = None,
        max_results: int = 1000,
        resolved_after: datetime = None
    ) -> List[IncidentTicket]:
        """
        Fetch resolved incident tickets from Jira.
        
        Args:
            project_key: Jira project key (e.g., "PROD", "INC")
            labels: Filter by labels (e.g., ["incident", "production"])
            max_results: Maximum number of tickets to fetch
            resolved_after: Only fetch tickets resolved after this date
            
        Returns:
            List of parsed IncidentTicket objects
        """
        # Build JQL query
        jql_parts = ["status in (Resolved, Closed, Done)"]
        
        if project_key:
            jql_parts.append(f"project = {project_key}")
        
        if labels:
            label_query = " OR ".join([f'labels = "{label}"' for label in labels])
            jql_parts.append(f"({label_query})")
        
        if resolved_after:
            date_str = resolved_after.strftime("%Y-%m-%d")
            jql_parts.append(f'resolved >= "{date_str}"')
        
        jql = " AND ".join(jql_parts) + " ORDER BY resolved DESC"
        
        logger.info(f"Fetching tickets with JQL: {jql}")
        
        tickets = []
        start_at = 0
        
        while len(tickets) < max_results:
            batch = self.client.search_issues(
                jql,
                startAt=start_at,
                maxResults=min(100, max_results - len(tickets)),
                expand='changelog'
            )
            
            if not batch:
                break
            
            for issue in batch:
                ticket = self._parse_issue(issue)
                if ticket.stack_trace and ticket.resolution:
                    tickets.append(ticket)
            
            start_at += len(batch)
            
            if len(batch) < 100:
                break
        
        logger.info(f"Fetched {len(tickets)} usable incident tickets")
        return tickets
    
    def _parse_issue(self, issue) -> IncidentTicket:
        """Parse a Jira issue into an IncidentTicket."""
        fields = issue.fields
        
        # Extract stack trace from description
        description = fields.description or ""
        stack_trace = self._extract_stack_trace(description)
        
        # Extract resolution from comments and resolution field
        resolution = self._extract_resolution(issue)
        
        return IncidentTicket(
            key=issue.key,
            summary=fields.summary,
            stack_trace=stack_trace,
            resolution=resolution,
            created=datetime.fromisoformat(fields.created.replace('Z', '+00:00')),
            resolved=datetime.fromisoformat(fields.resolutiondate.replace('Z', '+00:00')) if fields.resolutiondate else None,
            labels=fields.labels or [],
            priority=fields.priority.name if fields.priority else "Medium"
        )
    
    def _extract_stack_trace(self, text: str) -> Optional[str]:
        """Extract stack trace from ticket description."""
        if not text:
            return None
        
        for pattern in self.STACK_TRACE_PATTERNS:
            match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
            if match:
                trace = match.group(1) if match.lastindex else match.group(0)
                return trace.strip()
        
        return None
    
    def _extract_resolution(self, issue) -> Optional[str]:
        """Extract resolution from comments or resolution field."""
        resolutions = []
        
        # Check resolution field
        if issue.fields.resolution:
            resolution_name = issue.fields.resolution.name
            if resolution_name not in ["Done", "Resolved", "Fixed"]:
                resolutions.append(resolution_name)
        
        # Check comments for resolution details
        try:
            comments = self.client.comments(issue)
            for comment in comments:
                body = comment.body.lower()
                for keyword in self.RESOLUTION_KEYWORDS:
                    if keyword in body:
                        # Extract the sentence/paragraph containing the keyword
                        idx = body.find(keyword)
                        start = max(0, body.rfind('\n', 0, idx) + 1)
                        end = body.find('\n', idx)
                        if end == -1:
                            end = len(body)
                        resolution_text = comment.body[start:end].strip()
                        if len(resolution_text) > 20:
                            resolutions.append(resolution_text)
                        break
        except Exception as e:
            logger.warning(f"Could not fetch comments for {issue.key}: {e}")
        
        if resolutions:
            return " | ".join(resolutions[:3])  # Combine top 3 resolution snippets
        
        return None


class KnowledgeBaseSeeder:
    """
    Seeds the vector database with historical incident data from Jira.
    """
    
    def __init__(self, vector_db, jira_connector: JiraConnector = None):
        """
        Initialize the seeder.
        
        Args:
            vector_db: VectorDBService instance
            jira_connector: Optional JiraConnector instance
        """
        self.vector_db = vector_db
        self.jira = jira_connector
    
    def seed_from_jira(
        self,
        project_key: str = None,
        labels: List[str] = None,
        max_tickets: int = 1000
    ) -> Dict[str, Any]:
        """
        Seed knowledge base with Jira tickets.
        
        Args:
            project_key: Jira project to pull from
            labels: Labels to filter by
            max_tickets: Maximum tickets to import
            
        Returns:
            Summary of seeding operation
        """
        if not self.jira:
            raise RuntimeError("Jira connector not configured")
        
        logger.info("Starting knowledge base seeding from Jira...")
        
        tickets = self.jira.fetch_resolved_incidents(
            project_key=project_key,
            labels=labels or ["incident", "production", "bug"],
            max_results=max_tickets
        )
        
        success_count = 0
        error_count = 0
        
        for ticket in tickets:
            try:
                self.vector_db.learn_resolution(
                    stack_trace=ticket.stack_trace,
                    resolution=ticket.resolution,
                    incident_id=ticket.key
                )
                success_count += 1
            except Exception as e:
                logger.warning(f"Failed to index {ticket.key}: {e}")
                error_count += 1
        
        summary = {
            "total_fetched": len(tickets),
            "indexed_successfully": success_count,
            "errors": error_count,
            "project": project_key,
            "labels": labels
        }
        
        logger.info(f"Seeding complete: {summary}")
        return summary
    
    def seed_from_csv(self, csv_path: str) -> Dict[str, Any]:
        """
        Seed knowledge base from a CSV file.
        
        Expected CSV format:
        incident_id,stack_trace,resolution
        
        Args:
            csv_path: Path to CSV file
            
        Returns:
            Summary of seeding operation
        """
        import csv
        
        success_count = 0
        error_count = 0
        
        with open(csv_path, 'r') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                try:
                    self.vector_db.learn_resolution(
                        stack_trace=row['stack_trace'],
                        resolution=row['resolution'],
                        incident_id=row.get('incident_id', f"csv_{success_count}")
                    )
                    success_count += 1
                except Exception as e:
                    logger.warning(f"Failed to index row: {e}")
                    error_count += 1
        
        return {
            "indexed_successfully": success_count,
            "errors": error_count,
            "source": csv_path
        }
    
    def seed_from_json(self, json_path: str) -> Dict[str, Any]:
        """
        Seed knowledge base from a JSON file.
        
        Expected JSON format:
        [
            {"incident_id": "...", "stack_trace": "...", "resolution": "..."},
            ...
        ]
        
        Args:
            json_path: Path to JSON file
            
        Returns:
            Summary of seeding operation
        """
        import json
        
        with open(json_path, 'r') as f:
            incidents = json.load(f)
        
        success_count = 0
        error_count = 0
        
        for i, incident in enumerate(incidents):
            try:
                self.vector_db.learn_resolution(
                    stack_trace=incident['stack_trace'],
                    resolution=incident['resolution'],
                    incident_id=incident.get('incident_id', f"json_{i}")
                )
                success_count += 1
            except Exception as e:
                logger.warning(f"Failed to index incident: {e}")
                error_count += 1
        
        return {
            "indexed_successfully": success_count,
            "errors": error_count,
            "source": json_path
        }
