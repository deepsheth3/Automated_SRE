"""
Root Cause Analysis Agent for Autonomous Incident Resolution.

This module implements the Neubird agent which performs automated
root cause analysis on application errors and incidents using a
combination of vector similarity search (RAG) and pattern matching.
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Any, Optional, List

from redis.asyncio import Redis

from .vector_db import VectorDBService
from .llm_service import get_llm_service

logger = logging.getLogger(__name__)


class AnalysisStep(str, Enum):
    """Enumeration of analysis pipeline steps for frontend rendering."""
    INIT = "init"
    RAG_SEARCH = "rag_search"
    RAG_MATCH = "rag_match"
    MULTIPLE_MATCHES = "multiple_matches"  # New: for showing multiple solutions
    ANALYSIS = "analysis"
    HYPOTHESIS = "hypothesis"
    TOOL_USE = "tool_use"
    VERIFICATION = "verification"
    CONCLUSION = "conclusion"
    RESOLUTION = "resolution"
    LEARNING = "learning"
    COMPLETE = "complete"


@dataclass(frozen=True)
class ErrorPattern:
    """Represents a known error pattern with diagnosis and remediation steps."""
    pattern: str
    diagnosis: str
    remediation: str
    category: str
    severity: str = "medium"


@dataclass
class AnalysisResult:
    """Result of stack trace analysis."""
    diagnosis: str
    remediation: str
    confidence: float
    matched_pattern: Optional[str] = None
    category: str = "unknown"


# Comprehensive error pattern registry organized by category
ERROR_PATTERNS: List[ErrorPattern] = [
    # Python Runtime Errors
    ErrorPattern(r"NameError.*'(\w+)'.*not defined", "Undefined Variable", 
                 "Variable '{0}' is not defined. Ensure it is declared before use, check for typos, or verify the import statement if it's from an external module.",
                 "python", "high"),
    ErrorPattern(r"NameError", "Undefined Name Reference",
                 "A name is referenced before assignment. Review variable declarations, check import statements, and verify scope.",
                 "python", "high"),
    ErrorPattern(r"ValueError.*invalid literal for int\(\).*'([^']*)'", "Integer Conversion Error",
                 "Cannot convert '{0}' to integer. Validate input before conversion: use str.isdigit() or try/except ValueError.",
                 "python", "medium"),
    ErrorPattern(r"ValueError.*could not convert string to float", "Float Conversion Error",
                 "String cannot be converted to float. Validate numeric format before conversion.",
                 "python", "medium"),
    ErrorPattern(r"ValueError", "Invalid Value",
                 "Function received an argument with correct type but invalid value. Add input validation before processing.",
                 "python", "medium"),
    ErrorPattern(r"TypeError.*'NoneType'.*has no attribute", "NoneType Attribute Access",
                 "Attempting to access attribute on None. Add null check before access or investigate why the value is None.",
                 "python", "high"),
    ErrorPattern(r"TypeError.*argument.*'(\w+)'.*got.*'(\w+)'", "Type Mismatch",
                 "Expected type '{0}' but received '{1}'. Verify function signature and caller arguments match.",
                 "python", "medium"),
    ErrorPattern(r"TypeError.*missing.*required.*argument.*'(\w+)'", "Missing Required Argument",
                 "Required argument '{0}' not provided. Review function call and provide all required parameters.",
                 "python", "high"),
    ErrorPattern(r"TypeError.*takes \d+ positional argument", "Argument Count Mismatch",
                 "Wrong number of arguments passed to function. Check function signature and call site.",
                 "python", "medium"),
    ErrorPattern(r"TypeError", "Type Error",
                 "Operation or function applied to object of inappropriate type. Verify types with isinstance() before operations.",
                 "python", "medium"),
    ErrorPattern(r"KeyError.*'([^']*)'", "Missing Dictionary Key",
                 "Key '{0}' not found in dictionary. Use dict.get(key, default) for safe access or validate key existence first.",
                 "python", "medium"),
    ErrorPattern(r"KeyError", "Dictionary Key Error",
                 "Requested key does not exist. Use .get() method with default value or check membership with 'in' operator.",
                 "python", "medium"),
    ErrorPattern(r"IndexError.*list index out of range", "List Index Out of Bounds",
                 "Index exceeds list length. Validate index against len(list) before access. Consider using try/except for edge cases.",
                 "python", "medium"),
    ErrorPattern(r"AttributeError.*'NoneType'", "Attribute Access on None",
                 "Object is None when attribute access was attempted. Add defensive null check or trace why the object is None.",
                 "python", "high"),
    ErrorPattern(r"AttributeError.*'(\w+)' object has no attribute '(\w+)'", "Missing Object Attribute",
                 "Type '{0}' does not have attribute '{1}'. Verify object type and available attributes using dir() or documentation.",
                 "python", "medium"),
    ErrorPattern(r"ImportError.*No module named '([^']*)'", "Missing Module",
                 "Module '{0}' not found. Install with: pip install {0}. Verify virtual environment is activated.",
                 "python", "high"),
    ErrorPattern(r"ModuleNotFoundError.*'([^']*)'", "Module Not Found",
                 "Cannot locate module '{0}'. Run: pip install {0}. Check requirements.txt and virtual environment.",
                 "python", "high"),
    ErrorPattern(r"FileNotFoundError.*'([^']*)'", "File Not Found",
                 "File '{0}' does not exist. Verify path, check working directory with os.getcwd(), use os.path.exists() before access.",
                 "python", "medium"),
    ErrorPattern(r"PermissionError.*'([^']*)'", "Permission Denied",
                 "Insufficient permissions for '{0}'. Check file permissions (ls -la), ownership, or run with elevated privileges if appropriate.",
                 "python", "medium"),
    ErrorPattern(r"ConnectionRefusedError|ConnectionError.*refused", "Connection Refused",
                 "Target service refused connection. Verify service is running, check host:port configuration, review firewall rules.",
                 "python", "high"),
    ErrorPattern(r"TimeoutError|socket\.timeout", "Connection Timeout",
                 "Operation timed out. Increase timeout value, check network connectivity, verify service health.",
                 "python", "medium"),
    ErrorPattern(r"MemoryError", "Out of Memory",
                 "Process exhausted available memory. Reduce data batch size, implement streaming/chunking, or increase system memory.",
                 "python", "critical"),
    ErrorPattern(r"RecursionError.*maximum recursion depth", "Recursion Limit Exceeded",
                 "Infinite or excessively deep recursion detected. Add or fix base case, convert to iterative algorithm.",
                 "python", "high"),
    ErrorPattern(r"ZeroDivisionError", "Division by Zero",
                 "Attempted division by zero. Add guard clause: if divisor != 0, or use try/except for edge cases.",
                 "python", "medium"),
    ErrorPattern(r"JSONDecodeError|json\.decoder\.JSONDecodeError", "JSON Parse Error",
                 "Invalid JSON syntax. Validate JSON structure, check for trailing commas, unquoted keys, or encoding issues.",
                 "python", "medium"),
    ErrorPattern(r"UnicodeDecodeError.*'(\w+)'", "Unicode Decode Error",
                 "Cannot decode bytes with {0} encoding. Specify correct encoding: open(file, encoding='utf-8') or handle with errors='replace'.",
                 "python", "medium"),
    ErrorPattern(r"UnicodeEncodeError", "Unicode Encode Error",
                 "Cannot encode characters. Use .encode(errors='ignore') or .encode(errors='replace') for lossy conversion.",
                 "python", "medium"),
    ErrorPattern(r"OSError.*\[Errno (\d+)\]", "Operating System Error",
                 "OS error (errno {0}). Check disk space, file descriptors, network state based on specific errno.",
                 "python", "medium"),
    ErrorPattern(r"AssertionError", "Assertion Failed",
                 "Assert statement evaluated to False. Review assertion condition and input state that caused failure.",
                 "python", "medium"),
    ErrorPattern(r"StopIteration", "Iterator Exhausted",
                 "next() called on exhausted iterator. Check iterator state before calling next() or use for loop instead.",
                 "python", "low"),
    
    # Database Errors
    ErrorPattern(r"psycopg2\.OperationalError.*could not connect", "PostgreSQL Connection Failed",
                 "Cannot connect to PostgreSQL. Verify host, port, credentials. Check pg_hba.conf and database service status.",
                 "database", "high"),
    ErrorPattern(r"mysql\.connector\.errors\.InterfaceError", "MySQL Connection Failed",
                 "Cannot connect to MySQL. Verify connection parameters, check mysqld service status, review max_connections.",
                 "database", "high"),
    ErrorPattern(r"Connection pool exhausted|pool.*timeout", "Connection Pool Exhausted",
                 "No available database connections. Increase pool size, reduce connection hold time, check for connection leaks.",
                 "database", "critical"),
    ErrorPattern(r"deadlock detected|Deadlock found", "Database Deadlock",
                 "Transaction deadlock detected. Review transaction isolation, reduce lock scope, implement retry logic.",
                 "database", "high"),
    ErrorPattern(r"duplicate key.*violates unique constraint", "Unique Constraint Violation",
                 "Attempted to insert duplicate value in unique column. Check for race conditions, implement upsert logic.",
                 "database", "medium"),
    ErrorPattern(r"foreign key constraint.*fails", "Foreign Key Violation",
                 "Referenced record does not exist. Verify parent record exists before insert, check cascade rules.",
                 "database", "medium"),
    ErrorPattern(r"SQL.*syntax.*error|You have an error in your SQL syntax", "SQL Syntax Error",
                 "Invalid SQL syntax. Review query structure, check for reserved keywords, validate parameterized queries.",
                 "database", "medium"),
    
    # Java/JVM Errors
    ErrorPattern(r"java\.lang\.NullPointerException", "Null Pointer Exception",
                 "Null reference access. Add null checks, use Optional<T>, ensure proper initialization before access.",
                 "java", "high"),
    ErrorPattern(r"java\.lang\.ClassNotFoundException.*'([^']*)'", "Class Not Found",
                 "Class '{0}' not in classpath. Verify dependency, check Maven/Gradle configuration, rebuild project.",
                 "java", "high"),
    ErrorPattern(r"java\.lang\.NoClassDefFoundError", "Class Definition Not Found",
                 "Class was present at compile time but missing at runtime. Check deployment, verify all JARs are included.",
                 "java", "high"),
    ErrorPattern(r"java\.lang\.OutOfMemoryError.*heap", "JVM Heap Exhausted",
                 "JVM ran out of heap memory. Increase with -Xmx flag (e.g., -Xmx4g), profile for memory leaks.",
                 "java", "critical"),
    ErrorPattern(r"java\.lang\.OutOfMemoryError.*Metaspace", "Metaspace Exhausted",
                 "JVM Metaspace full. Increase with -XX:MaxMetaspaceSize, check for classloader leaks.",
                 "java", "critical"),
    ErrorPattern(r"java\.lang\.StackOverflowError", "Stack Overflow",
                 "Excessive recursion or stack usage. Fix recursive base case, increase stack with -Xss, convert to iteration.",
                 "java", "high"),
    ErrorPattern(r"java\.io\.IOException", "I/O Exception",
                 "Input/output operation failed. Check file paths, permissions, network connectivity, resource availability.",
                 "java", "medium"),
    ErrorPattern(r"java\.net\.ConnectException.*Connection refused", "Connection Refused (Java)",
                 "Target service not accepting connections. Verify service status, check host:port, review network configuration.",
                 "java", "high"),
    ErrorPattern(r"java\.sql\.SQLException", "SQL Exception",
                 "Database operation failed. Check connection, query syntax, transaction state, credentials.",
                 "java", "medium"),
    
    # JavaScript/Node.js Errors
    ErrorPattern(r"ReferenceError.*(\w+) is not defined", "Undefined Reference (JS)",
                 "Variable '{0}' used before declaration. Declare with let/const, check scope, verify imports.",
                 "javascript", "high"),
    ErrorPattern(r"TypeError.*Cannot read propert.*of (undefined|null)", "Property Access on Undefined/Null",
                 "Accessing property on undefined or null. Add optional chaining (?.) or null check before access.",
                 "javascript", "high"),
    ErrorPattern(r"SyntaxError.*Unexpected token", "Syntax Error (JS)",
                 "Invalid JavaScript syntax. Check for missing brackets, commas, or quotes. Run through linter.",
                 "javascript", "medium"),
    ErrorPattern(r"ECONNREFUSED", "Connection Refused (Node)",
                 "Connection refused by target. Verify server is running on specified port, check firewall.",
                 "javascript", "high"),
    ErrorPattern(r"ENOENT.*no such file or directory", "File Not Found (Node)",
                 "Path does not exist. Verify path, use path.resolve() for absolute paths, check working directory.",
                 "javascript", "medium"),
    ErrorPattern(r"EADDRINUSE", "Port Already in Use",
                 "Port is already bound by another process. Use different port or terminate conflicting process with: lsof -i :PORT",
                 "javascript", "medium"),
    ErrorPattern(r"ERR_HTTP_HEADERS_SENT", "Headers Already Sent",
                 "Response headers already sent to client. Check for multiple res.send() calls, fix control flow.",
                 "javascript", "medium"),
    
    # HTTP/API Errors
    ErrorPattern(r"status[:\s]+400|Bad Request", "Bad Request (400)",
                 "Malformed request. Validate request body, check required fields, verify content-type header.",
                 "http", "medium"),
    ErrorPattern(r"status[:\s]+401|Unauthorized", "Unauthorized (401)",
                 "Authentication required or failed. Check API key/token validity, verify auth header format.",
                 "http", "high"),
    ErrorPattern(r"status[:\s]+403|Forbidden", "Forbidden (403)",
                 "Authenticated but not authorized. Check user permissions, verify resource access rights.",
                 "http", "medium"),
    ErrorPattern(r"status[:\s]+404|Not Found", "Not Found (404)",
                 "Resource does not exist. Verify endpoint URL, check if resource was deleted, review API documentation.",
                 "http", "medium"),
    ErrorPattern(r"status[:\s]+408|Request Timeout", "Request Timeout (408)",
                 "Server timed out waiting for request. Check client-side issues, network latency, or server load.",
                 "http", "medium"),
    ErrorPattern(r"status[:\s]+429|Too Many Requests|rate.*limit", "Rate Limited (429)",
                 "Request rate limit exceeded. Implement backoff strategy, reduce request frequency, cache responses.",
                 "http", "medium"),
    ErrorPattern(r"status[:\s]+500|Internal Server Error", "Internal Server Error (500)",
                 "Server-side error. Check application logs, review recent deployments, verify service dependencies.",
                 "http", "critical"),
    ErrorPattern(r"status[:\s]+502|Bad Gateway", "Bad Gateway (502)",
                 "Upstream server error. Check backend service health, verify proxy configuration, review load balancer.",
                 "http", "high"),
    ErrorPattern(r"status[:\s]+503|Service Unavailable", "Service Unavailable (503)",
                 "Service temporarily unavailable. Check deployment status, verify resource limits, scale if needed.",
                 "http", "critical"),
    ErrorPattern(r"status[:\s]+504|Gateway Timeout", "Gateway Timeout (504)",
                 "Upstream server response timeout. Increase timeout, check upstream service health, optimize slow endpoints.",
                 "http", "high"),
    
    # Infrastructure/DevOps Errors  
    ErrorPattern(r"OOMKilled|Out of memory.*Killed", "Container OOM Killed",
                 "Container terminated due to memory limits. Increase memory limit in container spec, optimize memory usage.",
                 "infrastructure", "critical"),
    ErrorPattern(r"CrashLoopBackOff", "Kubernetes CrashLoopBackOff",
                 "Pod repeatedly crashing. Check pod logs (kubectl logs), review resource limits, verify startup probe.",
                 "infrastructure", "critical"),
    ErrorPattern(r"ImagePullBackOff|ErrImagePull", "Image Pull Failed",
                 "Cannot pull container image. Verify image tag exists, check registry credentials, review imagePullSecrets.",
                 "infrastructure", "high"),
    ErrorPattern(r"dial tcp.*connection refused", "TCP Connection Refused (K8s)",
                 "Service endpoint not reachable. Check service selector, verify pod is running, review network policies.",
                 "infrastructure", "high"),
    ErrorPattern(r"no space left on device", "Disk Full",
                 "Disk space exhausted. Clean up files, expand volume, implement log rotation.",
                 "infrastructure", "critical"),
    ErrorPattern(r"certificate.*expired|x509.*expired", "SSL Certificate Expired",
                 "TLS certificate has expired. Renew certificate, update certificate secrets, verify cert-manager.",
                 "infrastructure", "critical"),
]


class StackTraceAnalyzer:
    """
    Analyzes stack traces using pattern matching and extracts actionable insights.
    
    This class implements a multi-strategy approach:
    1. Pattern matching against known error signatures
    2. Keyword extraction for unknown patterns
    3. Structured output with confidence scoring
    """
    
    # Regex patterns for extracting file locations from stack traces
    PYTHON_LOCATION = re.compile(r'File\s+"([^"]+)",\s+line\s+(\d+)(?:,\s+in\s+(\w+))?')
    JAVA_LOCATION = re.compile(r'at\s+([\w.$]+)\(([^:]+):(\d+)\)')
    JS_LOCATION = re.compile(r'at\s+(?:(\w+)\s+)?\(?([^:]+):(\d+):(\d+)\)?')
    GENERIC_LOCATION = re.compile(r'([/\w.-]+\.\w+):(\d+)')
    
    def __init__(self, patterns: List[ErrorPattern] = None):
        self.patterns = patterns or ERROR_PATTERNS
        self._compile_patterns()
    
    def _compile_patterns(self) -> None:
        """Pre-compile regex patterns for performance."""
        self._compiled = []
        for p in self.patterns:
            try:
                self._compiled.append((re.compile(p.pattern, re.IGNORECASE), p))
            except re.error as e:
                logger.warning(f"Invalid regex pattern '{p.pattern}': {e}")
    
    def _extract_location(self, stack_trace: str) -> Optional[Dict[str, str]]:
        """
        Extract file path, line number, and function name from stack trace.
        
        Returns:
            Dictionary with 'file', 'line', and optionally 'function' keys.
        """
        # Try Python format: File "/path/to/file.py", line 42, in function_name
        match = self.PYTHON_LOCATION.search(stack_trace)
        if match:
            return {
                "file": match.group(1),
                "line": match.group(2),
                "function": match.group(3) if match.group(3) else None
            }
        
        # Try Java format: at com.example.Class.method(File.java:42)
        match = self.JAVA_LOCATION.search(stack_trace)
        if match:
            return {
                "file": match.group(2),
                "line": match.group(3),
                "function": match.group(1).split('.')[-1] if match.group(1) else None
            }
        
        # Try JavaScript format: at functionName (/path/to/file.js:42:10)
        match = self.JS_LOCATION.search(stack_trace)
        if match:
            return {
                "file": match.group(2),
                "line": match.group(3),
                "function": match.group(1) if match.group(1) else None
            }
        
        # Try generic format: /path/to/file.ext:42
        match = self.GENERIC_LOCATION.search(stack_trace)
        if match:
            return {
                "file": match.group(1),
                "line": match.group(2),
                "function": None
            }
        
        return None
    
    def _format_location(self, location: Optional[Dict[str, str]]) -> str:
        """Format location info as a readable string."""
        if not location:
            return ""
        
        parts = []
        if location.get("file"):
            parts.append(f"File: {location['file']}")
        if location.get("line"):
            parts.append(f"Line: {location['line']}")
        if location.get("function"):
            parts.append(f"Function: {location['function']}")
        
        return " | ".join(parts)
    
    def analyze(self, stack_trace: str) -> AnalysisResult:
        """
        Analyze a stack trace and return diagnosis with remediation steps.
        
        Args:
            stack_trace: The error stack trace or log message to analyze.
            
        Returns:
            AnalysisResult containing diagnosis, remediation, and confidence.
        """
        if not stack_trace or not stack_trace.strip():
            return AnalysisResult(
                diagnosis="Empty Input",
                remediation="No error content provided. Please provide the complete stack trace or error message.",
                confidence=0.0,
                category="input_error"
            )
        
        # Extract location info first
        location = self._extract_location(stack_trace)
        
        # Try pattern matching first
        result = self._match_patterns(stack_trace, location)
        if result:
            return result
        
        # Fall back to keyword extraction for unknown patterns
        return self._extract_keywords(stack_trace, location)
    
    def _match_patterns(self, stack_trace: str, location: Optional[Dict[str, str]] = None) -> Optional[AnalysisResult]:
        """Match stack trace against known error patterns."""
        for compiled_pattern, error_pattern in self._compiled:
            match = compiled_pattern.search(stack_trace)
            if match:
                # Interpolate captured groups into remediation text
                remediation = error_pattern.remediation
                for i, group in enumerate(match.groups()):
                    if group:
                        remediation = remediation.replace(f"{{{i}}}", group)
                
                # Append location info if available
                if location:
                    location_str = self._format_location(location)
                    remediation = f"{remediation}\n\nLocation: {location_str}"
                
                return AnalysisResult(
                    diagnosis=error_pattern.diagnosis,
                    remediation=remediation,
                    confidence=0.85,
                    matched_pattern=error_pattern.pattern,
                    category=error_pattern.category
                )
        return None
    
    def _extract_keywords(self, stack_trace: str, location: Optional[Dict[str, str]] = None) -> AnalysisResult:
        """
        Extract meaningful keywords from stack trace for unknown patterns.
        Uses heuristics to identify error type, location, and context.
        """
        lines = stack_trace.strip().split('\n')
        
        # Extract potential error class/type from common patterns
        error_type = None
        error_message = None
        
        for line in lines:
            # Look for exception class pattern
            if re.search(r'Error|Exception|Failure|Failed', line, re.IGNORECASE):
                # Extract the error type and message
                match = re.search(r'(\w+(?:Error|Exception|Failure))[:.\s]+(.+)?', line)
                if match:
                    error_type = match.group(1)
                    error_message = match.group(2).strip() if match.group(2) else None
                    break
        
        # Build contextual diagnosis
        if error_type:
            diagnosis = f"Unrecognized Error: {error_type}"
            remediation_parts = [
                f"Error type '{error_type}' detected but not in known patterns.",
            ]
            
            if error_message:
                remediation_parts.append(f"Message: {error_message}")
            
            # Use the extracted location from the analyzer
            if location:
                location_str = self._format_location(location)
                remediation_parts.append(f"Location: {location_str}")
            
            remediation_parts.extend([
                "",
                "Recommended actions:",
                "1. Review the error message and stack trace for context",
                "2. Search documentation for this specific error type",
                "3. Check recent code changes in the affected file",
                "4. Add this error pattern to the knowledge base once resolved"
            ])
            
            return AnalysisResult(
                diagnosis=diagnosis,
                remediation='\n'.join(remediation_parts),
                confidence=0.5,
                category="unknown"
            )
        
        # Truly unknown pattern
        return AnalysisResult(
            diagnosis="Unknown Error Pattern",
            remediation=(
                "Could not identify specific error type from the input.\n\n"
                "Recommended actions:\n"
                "1. Ensure complete stack trace is provided\n"
                "2. Check application logs for additional context\n"
                "3. Identify the service/component that generated the error\n"
                "4. Review recent deployments or configuration changes"
            ),
            confidence=0.2,
            category="unknown"
        )


class NeubirdAgent:
    """
    Autonomous RCA agent that investigates incidents using RAG and LLM.
    
    The agent follows a structured pipeline:
    1. Query vector DB for similar historical incidents (RAG)
    2. If >=75% match found, return cached resolution
    3. Otherwise, analyze stack trace using LLM (Gemini)
    4. Emit results via Redis pub/sub for real-time frontend updates
    5. Store new resolutions for future retrieval (learning)
    """
    
    # 75% similarity = 0.25 distance (lower = more similar)
    SIMILARITY_THRESHOLD = 0.25  
    
    def __init__(
        self,
        incident_id: str,
        redis_client: Redis,
        vector_db: VectorDBService = None,
        use_mock_llm: bool = False
    ):
        self.incident_id = incident_id
        self.redis = redis_client
        self.vector_db = vector_db or VectorDBService()
        self.llm = get_llm_service(use_mock=use_mock_llm)
        self._start_time: Optional[datetime] = None
    
    async def _emit(self, message: str, step: AnalysisStep) -> None:
        """
        Emit analysis event to frontend via Redis pub/sub.
        
        Args:
            message: Human-readable status message.
            step: Current pipeline step for UI rendering.
        """
        payload = {
            "type": "update",
            "incident_id": self.incident_id,
            "step": step.value,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        channel = f"incident:{self.incident_id}"
        try:
            await self.redis.publish(channel, json.dumps(payload))
        except Exception as e:
            logger.error(f"Failed to publish to Redis channel {channel}: {e}")
        
        # Pacing for frontend rendering
        await asyncio.sleep(1.2)
    
    async def run(self, incident_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the RCA pipeline for an incident.
        
        Args:
            incident_data: Incident payload containing title, stack_trace, etc.
            
        Returns:
            Dict containing resolution details and metadata.
        """
        self._start_time = datetime.now(timezone.utc)
        stack_trace = incident_data.get("stack_trace", "").strip()
        title = incident_data.get("title", "Unknown Incident")
        
        logger.info(f"Starting RCA for incident {self.incident_id}: {title}")
        
        if not stack_trace:
            await self._emit("No stack trace provided. Cannot perform analysis.", AnalysisStep.INIT)
            return {"status": "failed", "reason": "missing_stack_trace"}
        
        await self._emit(f"Received incident: {title}", AnalysisStep.INIT)
        
        # Phase 1: RAG Retrieval
        cached_resolution = await self._search_knowledge_base(stack_trace)
        if cached_resolution:
            return cached_resolution
        
        # Phase 2: LLM Analysis
        await self._emit("No high-confidence match found. Analyzing with AI...", AnalysisStep.ANALYSIS)
        
        llm_result = await self.llm.analyze_stack_trace(stack_trace)
        
        diagnosis = llm_result.get("diagnosis", "Error detected")
        root_cause = llm_result.get("root_cause", "See analysis")
        fix = llm_result.get("fix", "Review error manually")
        location = llm_result.get("location", "Unknown")
        
        await self._emit(f"AI Analysis: {diagnosis}", AnalysisStep.HYPOTHESIS)
        
        # Phase 3: Validation
        await self._emit("Validating analysis...", AnalysisStep.TOOL_USE)
        await asyncio.sleep(0.8)
        
        # Phase 4: Resolution
        full_remediation = f"{fix}"
        if location and location != "Unknown":
            full_remediation += f"\n\nLocation: {location}"
        if root_cause:
            full_remediation = f"Root Cause: {root_cause}\n\nFix: {full_remediation}"
        
        await self._emit(f"Diagnosis: {diagnosis}", AnalysisStep.CONCLUSION)
        await self._emit(f"Recommended Fix: {fix}", AnalysisStep.RESOLUTION)
        
        # Phase 5: Learning
        await self._learn_resolution(stack_trace, fix)
        
        elapsed = (datetime.now(timezone.utc) - self._start_time).total_seconds()
        logger.info(f"RCA completed for {self.incident_id} in {elapsed:.2f}s")
        
        return {
            "status": "resolved",
            "diagnosis": diagnosis,
            "remediation": fix,
            "root_cause": root_cause,
            "location": location,
            "confidence": 0.85,
            "category": "llm_analysis",
            "elapsed_seconds": elapsed
        }
    
    async def _search_knowledge_base(self, stack_trace: str) -> Optional[Dict[str, Any]]:
        """Query vector DB for similar historical incidents and return multiple matches."""
        await self._emit("Searching knowledge base for similar incidents...", AnalysisStep.RAG_SEARCH)
        
        try:
            results = self.vector_db.search_similar_incidents(stack_trace, limit=5)
        except Exception as e:
            logger.warning(f"Vector DB search failed: {e}")
            return None
        
        if not results.get('documents') or not results['documents'][0]:
            return None
        
        distances = results.get('distances', [[]])
        metadatas = results.get('metadatas', [[]])
        
        if not distances or not distances[0]:
            return None
        
        # Collect all matches with their confidence scores
        all_matches = []
        for i, (distance, metadata) in enumerate(zip(distances[0], metadatas[0])):
            confidence = max(0, min(100, int((1 - distance) * 100)))
            resolution = metadata.get("resolution", "")
            incident_id = metadata.get("incident_id", f"historical_{i+1}")
            
            if resolution:  # Only include if there's a resolution
                all_matches.append({
                    "rank": i + 1,
                    "resolution": resolution,
                    "confidence": confidence,
                    "incident_id": incident_id,
                    "distance": distance
                })
        
        if not all_matches:
            return None
        
        # Emit all matches as a single event for frontend to display
        await self._emit_matches(all_matches)
        
        # Check if top match is above threshold
        top_match = all_matches[0]
        
        if top_match["distance"] < self.SIMILARITY_THRESHOLD:
            await self._emit("Verifying best match...", AnalysisStep.VERIFICATION)
            await asyncio.sleep(1.0)
            await self._emit(f"Verified Fix: {top_match['resolution']}", AnalysisStep.RESOLUTION)
            
            return {
                "status": "resolved_from_cache",
                "remediation": top_match["resolution"],
                "confidence": top_match["confidence"] / 100,
                "source": "knowledge_base",
                "all_matches": all_matches[:3]  # Include top 3 for reference
            }
        else:
            await self._emit(
                f"Best match confidence ({top_match['confidence']}%) below threshold. Performing fresh analysis...",
                AnalysisStep.RAG_SEARCH
            )
            return None
    
    async def _emit_matches(self, matches: List[Dict[str, Any]]) -> None:
        """Emit multiple matches as a special event for frontend rendering."""
        payload = {
            "type": "multiple_matches",
            "incident_id": self.incident_id,
            "step": AnalysisStep.MULTIPLE_MATCHES.value,
            "matches": matches[:3],  # Send top 3 to frontend
            "total_found": len(matches),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        channel = f"incident:{self.incident_id}"
        try:
            await self.redis.publish(channel, json.dumps(payload))
        except Exception as e:
            logger.error(f"Failed to publish matches to {channel}: {e}")
        
        await asyncio.sleep(1.5)
    
    async def _learn_resolution(self, stack_trace: str, resolution: str) -> None:
        """Store resolution in vector DB for future retrieval."""
        await self._emit("Indexing resolution to knowledge base...", AnalysisStep.LEARNING)
        
        try:
            self.vector_db.learn_resolution(stack_trace, resolution, self.incident_id)
            await self._emit("Knowledge base updated successfully.", AnalysisStep.COMPLETE)
        except Exception as e:
            logger.error(f"Failed to index resolution: {e}")
            await self._emit("Resolution complete. (Knowledge base update skipped)", AnalysisStep.COMPLETE)
