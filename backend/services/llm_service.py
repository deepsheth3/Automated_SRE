"""
LLM Service for Root Cause Analysis.

This module provides LLM integration for analyzing stack traces and
generating diagnostic recommendations using Gemini API.
"""

import logging
import os
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# Try to import Google Generative AI
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    logger.warning("google-generativeai not installed. Run: pip install google-generativeai")


class LLMService:
    """
    LLM service for analyzing stack traces and generating fixes.
    Uses Google Gemini API.
    """
    
    SYSTEM_PROMPT = """You are an expert Site Reliability Engineer (SRE) AI assistant.
Your job is to analyze error logs and stack traces and provide:
1. A clear diagnosis of what went wrong
2. The root cause of the error
3. A specific, actionable fix

Be concise but thorough. Focus on practical solutions that a developer can immediately act on.
If you identify the file and line number, include that in your response.
"""

    ANALYSIS_PROMPT_TEMPLATE = """Analyze this error and provide a diagnosis and fix:

```
{stack_trace}
```

Respond in this exact format:
DIAGNOSIS: [One sentence describing what went wrong]
ROOT_CAUSE: [Why this error occurred]
FIX: [Specific steps to fix the issue]
LOCATION: [File and line if identifiable, otherwise "Unknown"]
"""

    def __init__(self, api_key: str = None, model: str = "gemini-2.0-flash"):
        """
        Initialize the LLM service.
        
        Args:
            api_key: Gemini API key (defaults to GEMINI_API_KEY env var)
            model: Model to use (default: gemini-1.5-flash for speed)
        """
        if not GENAI_AVAILABLE:
            raise RuntimeError(
                "google-generativeai package not installed. "
                "Run: pip install google-generativeai"
            )
        
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable not set")
        
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel(model)
        self.model_name = model
        logger.info(f"LLM Service initialized with model: {model}")
    
    async def analyze_stack_trace(self, stack_trace: str) -> Dict[str, Any]:
        """
        Analyze a stack trace using LLM and return structured diagnosis.
        
        Args:
            stack_trace: The error log or stack trace to analyze
            
        Returns:
            Dict with diagnosis, root_cause, fix, and location
        """
        prompt = self.ANALYSIS_PROMPT_TEMPLATE.format(stack_trace=stack_trace)
        
        try:
            # Use async-compatible call
            response = await self._generate_async(prompt)
            return self._parse_response(response)
        except Exception as e:
            logger.error(f"LLM analysis failed: {e}")
            return {
                "diagnosis": "LLM analysis failed",
                "root_cause": str(e),
                "fix": "Please check the error manually or verify your GEMINI_API_KEY",
                "location": "Unknown",
                "raw_response": None,
                "error": str(e)
            }
    
    async def _generate_async(self, prompt: str) -> str:
        """Generate response asynchronously."""
        import asyncio
        
        # Run in thread pool since genai is sync
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self.model.generate_content(
                [self.SYSTEM_PROMPT, prompt],
                generation_config={
                    "temperature": 0.3,  # Lower for more deterministic output
                    "max_output_tokens": 1024
                }
            )
        )
        return response.text
    
    def _parse_response(self, response_text: str) -> Dict[str, Any]:
        """Parse the structured response from the LLM."""
        result = {
            "diagnosis": "",
            "root_cause": "",
            "fix": "",
            "location": "Unknown",
            "raw_response": response_text
        }
        
        lines = response_text.strip().split('\n')
        current_key = None
        current_value = []
        
        for line in lines:
            line_upper = line.upper()
            
            if line_upper.startswith("DIAGNOSIS:"):
                if current_key:
                    result[current_key] = ' '.join(current_value).strip()
                current_key = "diagnosis"
                current_value = [line.split(":", 1)[1].strip()]
            elif line_upper.startswith("ROOT_CAUSE:") or line_upper.startswith("ROOT CAUSE:"):
                if current_key:
                    result[current_key] = ' '.join(current_value).strip()
                current_key = "root_cause"
                current_value = [line.split(":", 1)[1].strip()]
            elif line_upper.startswith("FIX:"):
                if current_key:
                    result[current_key] = ' '.join(current_value).strip()
                current_key = "fix"
                current_value = [line.split(":", 1)[1].strip()]
            elif line_upper.startswith("LOCATION:"):
                if current_key:
                    result[current_key] = ' '.join(current_value).strip()
                current_key = "location"
                current_value = [line.split(":", 1)[1].strip()]
            elif current_key:
                current_value.append(line.strip())
        
        # Save last key
        if current_key:
            result[current_key] = ' '.join(current_value).strip()
        
        # If parsing failed, use raw response
        if not result["diagnosis"] and not result["fix"]:
            result["diagnosis"] = "Analysis complete"
            result["fix"] = response_text.strip()
        
        return result


class MockLLMService:
    """
    Mock LLM service for testing without API calls.
    Returns deterministic responses based on error patterns.
    """
    
    def __init__(self):
        logger.info("Using MockLLMService (no API calls)")
    
    async def analyze_stack_trace(self, stack_trace: str) -> Dict[str, Any]:
        """Return mock analysis based on simple pattern matching."""
        import asyncio
        await asyncio.sleep(1.5)  # Simulate API latency
        
        stack_lower = stack_trace.lower()
        
        if "valueerror" in stack_lower:
            return {
                "diagnosis": "ValueError - Invalid value passed to function",
                "root_cause": "Input validation is missing or the value format is incorrect",
                "fix": "Add input validation before processing. Check if the value matches expected format.",
                "location": self._extract_location(stack_trace)
            }
        elif "keyerror" in stack_lower:
            return {
                "diagnosis": "KeyError - Missing dictionary key",
                "root_cause": "Attempting to access a key that doesn't exist in the dictionary",
                "fix": "Use dict.get(key, default) for safe access or check key existence with 'in' operator.",
                "location": self._extract_location(stack_trace)
            }
        elif "typeerror" in stack_lower:
            return {
                "diagnosis": "TypeError - Type mismatch in operation",
                "root_cause": "Operation performed on incompatible types",
                "fix": "Verify types before operations. Use isinstance() checks or proper type conversion.",
                "location": self._extract_location(stack_trace)
            }
        elif "connectionerror" in stack_lower or "connection" in stack_lower:
            return {
                "diagnosis": "Connection Error - Failed to establish connection",
                "root_cause": "Network connectivity issue, service unavailable, or incorrect endpoint",
                "fix": "Check service availability, network configuration, and connection parameters.",
                "location": self._extract_location(stack_trace)
            }
        else:
            return {
                "diagnosis": "Error detected in application",
                "root_cause": "See stack trace for details",
                "fix": "Review the error message and stack trace. Check application logs for more context.",
                "location": self._extract_location(stack_trace)
            }
    
    def _extract_location(self, stack_trace: str) -> str:
        """Extract file and line from stack trace."""
        import re
        
        # Python format
        match = re.search(r'File "([^"]+)", line (\d+)', stack_trace)
        if match:
            return f"{match.group(1)}:{match.group(2)}"
        
        return "Unknown"


def get_llm_service(use_mock: bool = False) -> "LLMService":
    """
    Factory function to get LLM service instance.
    
    Args:
        use_mock: If True, return MockLLMService (for testing)
        
    Returns:
        LLMService or MockLLMService instance
    """
    if use_mock:
        return MockLLMService()
    
    api_key = os.getenv("GEMINI_API_KEY")
    
    if not api_key or api_key == "your-api-key-here":
        logger.warning("No valid GEMINI_API_KEY found, using MockLLMService")
        return MockLLMService()
    
    if not GENAI_AVAILABLE:
        logger.warning("google-generativeai not installed, using MockLLMService")
        return MockLLMService()
    
    try:
        return LLMService(api_key=api_key)
    except Exception as e:
        logger.error(f"Failed to initialize LLMService: {e}, using MockLLMService")
        return MockLLMService()
