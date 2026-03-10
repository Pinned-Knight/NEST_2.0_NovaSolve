"""
Gemini API Client for NEST 2.0
Handles all interactions with Google's Gemini API using the new google.genai SDK.

Includes:
- Automatic retry with exponential back-off for 429 / 5xx errors
- Simple token-bucket rate limiter (default: 5 req/min for free-tier safety)
- In-memory response cache keyed on (method + prompt hash)
- A Streamlit singleton helper so the client is created only once per session
"""

from google import genai
from google.genai import types
from typing import Dict, Any, Optional
import hashlib
import json
import time
import threading


# ---------------------------------------------------------------------------
# Lightweight rate limiter (token-bucket, thread-safe)
# ---------------------------------------------------------------------------

class _RateLimiter:
    """Simple token-bucket rate limiter."""

    def __init__(self, max_calls: int = 5, period: float = 60.0):
        self.max_calls = max_calls
        self.period = period
        self._tokens = float(max_calls)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self):
        """Block until a token is available."""
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._last_refill
                self._tokens += elapsed * (self.max_calls / self.period)
                if self._tokens > self.max_calls:
                    self._tokens = float(self.max_calls)
                self._last_refill = now

                if self._tokens >= 1:
                    self._tokens -= 1
                    return
            # Not enough tokens — wait a short interval and retry
            time.sleep(0.5)


# Module-level singleton so all GeminiClient instances share one limiter
_rate_limiter = _RateLimiter(max_calls=5, period=60.0)


class GeminiClient:
    """Client for interacting with Google Gemini API."""

    # In-memory response cache  {cache_key: (response_text, timestamp)}
    _cache: Dict[str, tuple] = {}
    _CACHE_TTL = 300  # seconds (5 min)

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the Gemini client.
        
        Args:
            api_key: Gemini API key. If not provided, reads from Streamlit secrets.
        """
        self.api_key = api_key or self._get_api_key()
        self.client = None
        self.model_name = None
        
        # Ordered preference: best free-tier model first, lite fallback second
        self._model_candidates = ['gemini-2.5-flash', 'gemini-2.5-flash-lite']

        if self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
                self.model_name = self._model_candidates[0]
            except Exception as e:
                print(f"Warning: Failed to initialize Gemini: {e}")
                self.client = None
    
    def _get_api_key(self) -> Optional[str]:
        """Get API key from Streamlit secrets."""
        try:
            import streamlit as st
            if hasattr(st, 'secrets') and 'GEMINI_API_KEY' in st.secrets:
                return st.secrets['GEMINI_API_KEY']
        except Exception:
            pass
        
        return None

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _cache_key(prefix: str, text: str) -> str:
        return prefix + "::" + hashlib.sha256(text.encode()).hexdigest()

    @classmethod
    def _get_cached(cls, key: str) -> Optional[str]:
        entry = cls._cache.get(key)
        if entry and (time.time() - entry[1]) < cls._CACHE_TTL:
            return entry[0]
        cls._cache.pop(key, None)
        return None

    @classmethod
    def _set_cached(cls, key: str, value: str):
        cls._cache[key] = (value, time.time())

    # ------------------------------------------------------------------
    # Core call with retry + rate limiting
    # ------------------------------------------------------------------

    # Back-off schedule (seconds) — long enough for Google's free-tier
    # cooldown window to expire between each attempt.
    _BACKOFF_SCHEDULE = [15, 30, 45, 60]

    def _call_with_retry(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_output_tokens: int = 1024,
        cache_prefix: str = "gen",
    ) -> str:
        """
        Send *prompt* to Gemini with automatic retry, rate limiting, caching,
        and model fallback.

        Strategy:
        1. Return from cache if a recent identical prompt exists.
        2. Acquire a rate-limit token **before every attempt** (including retries).
        3. On 429 / 5xx, wait according to ``_BACKOFF_SCHEDULE`` then retry.
        4. After exhausting retries on the primary model, try the next model
           in ``_model_candidates`` from scratch.
        """
        # 1. Check cache
        ckey = self._cache_key(cache_prefix, prompt)
        cached = self._get_cached(ckey)
        if cached is not None:
            return cached

        last_err: Optional[Exception] = None

        for model in self._model_candidates:
            for idx, wait in enumerate(self._BACKOFF_SCHEDULE):
                # 2. Rate-limit — acquired before *every* attempt
                _rate_limiter.acquire()

                try:
                    response = self.client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            temperature=temperature,
                            top_p=0.8,
                            top_k=40,
                            max_output_tokens=max_output_tokens,
                        ),
                    )
                    result = response.text
                    # If we succeeded on a fallback model, remember it
                    if model != self.model_name:
                        print(f"[GeminiClient] Switched to fallback model {model}")
                        self.model_name = model
                    self._set_cached(ckey, result)
                    return result

                except Exception as e:
                    last_err = e
                    err_str = str(e)
                    retryable = ("429" in err_str or "RESOURCE_EXHAUSTED" in err_str
                                 or "500" in err_str or "503" in err_str)
                    if retryable:
                        attempt_num = idx + 1
                        total = len(self._BACKOFF_SCHEDULE)
                        print(f"[GeminiClient] {model} attempt {attempt_num}/{total} "
                              f"got {err_str[:80]}… waiting {wait}s")
                        time.sleep(wait)
                    else:
                        # Non-retryable error — stop immediately
                        return f"⚠️ API error: {err_str}"

            # All retries exhausted for this model — try next one
            print(f"[GeminiClient] All retries exhausted for {model}, trying next model…")

        total_attempts = len(self._model_candidates) * len(self._BACKOFF_SCHEDULE)
        return f"⚠️ Unable to generate content after {total_attempts} attempts: {last_err}"

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    def generate_site_summary(self, prompt: str, site_data: Dict[str, Any]) -> str:
        """Generate a site health summary."""
        if not self.is_available():
            return "⚠️ Gemini API not available. Please configure your API key."

        site_data_json = json.dumps(site_data, indent=2, sort_keys=True)
        full_prompt = prompt.format(site_data_json=site_data_json)
        return self._call_with_retry(full_prompt, cache_prefix="site_sum")
    
    def generate_subject_prioritization(self, prompt: str, site_id: str, subjects_data: list) -> str:
        """Generate subject prioritization recommendations for a site."""
        if not self.is_available():
            return "⚠️ Gemini API not available. Please configure your API key."

        import datetime
        subjects_json = json.dumps(subjects_data, indent=2, sort_keys=True)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        full_prompt = (prompt
                       .replace("{site_id}", str(site_id))
                       .replace("{subjects_json}", subjects_json)
                       .replace("{timestamp}", timestamp))

        # Evict any cached response so every click gets a fresh answer
        ckey = self._cache_key("subj_pri", full_prompt)
        self._cache.pop(ckey, None)

        return self._call_with_retry(
            full_prompt,
            temperature=0.7,
            max_output_tokens=4096,
            cache_prefix="subj_pri",
        )
    
    def generate_content(self, prompt: str) -> str:
        """General purpose content generation."""
        if not self.is_available():
            return "⚠️ Gemini API not available. Please configure your API key."

        return self._call_with_retry(prompt, cache_prefix="gen")
    
    def parse_natural_language_query(self, query_prompt: str, user_query: str) -> Dict[str, Any]:
        """Parse a natural language query into structured query parameters."""
        if not self.is_available():
            return {"error": "Gemini API not available"}

        try:
            full_prompt = query_prompt.format(user_query=user_query)
            response_text = self._call_with_retry(
                full_prompt, temperature=0.1, cache_prefix="nlq"
            )

            if response_text.startswith("⚠️"):
                return {"error": response_text}

            response_text = response_text.strip()
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()

            return json.loads(response_text)

        except json.JSONDecodeError as e:
            return {"error": f"Failed to parse query structure: {str(e)}"}
        except Exception as e:
            return {"error": f"Query parsing failed: {str(e)}"}
    
    def generate_query_response(self, response_prompt: str, user_query: str, data_summary: str) -> str:
        """Generate a natural language response based on query results."""
        if not self.is_available():
            return "⚠️ Gemini API not available. Please configure your API key."

        full_prompt = response_prompt.format(user_query=user_query, data_summary=data_summary)
        return self._call_with_retry(full_prompt, cache_prefix="qresp")
    
    def generate_executive_summary(self, prompt: str, portfolio_data: Dict[str, Any]) -> str:
        """Generate an executive summary for leadership meetings."""
        if not self.is_available():
            return "⚠️ Gemini API not available. Please configure your API key."

        import datetime
        portfolio_data_json = json.dumps(portfolio_data, indent=2, sort_keys=True)
        
        # Extract study IDs for the prompt template
        worst_study_id = portfolio_data.get('worst_study', {}).get('id', 'N/A')
        best_study_id = portfolio_data.get('best_study', {}).get('id', 'N/A')
        report_date = datetime.datetime.now().strftime("%B %d, %Y")
        
        # Use manual replacement instead of .format() because the JSON
        # payload contains literal { } that would confuse str.format().
        full_prompt = prompt.replace("{portfolio_data_json}", portfolio_data_json)
        full_prompt = full_prompt.replace("{worst_study_id}", worst_study_id)
        full_prompt = full_prompt.replace("{best_study_id}", best_study_id)
        full_prompt = full_prompt.replace("{report_date}", report_date)
        
        # Caching enabled — _call_with_retry uses a 5-min TTL cache,
        # so repeated clicks within that window return the same answer.
        return self._call_with_retry(
            full_prompt,
            temperature=0.7,
            max_output_tokens=2048,
            cache_prefix="exec_sum",
        )
    
    def generate_subject_dossier(self, prompt: str, subject_data: Dict[str, Any]) -> str:
        """Generate a CRA follow-up dossier summary for a subject."""
        if not self.is_available():
            return "⚠️ Gemini API not available. Please configure your API key."

        subject_data_json = json.dumps(subject_data, indent=2, sort_keys=True)
        full_prompt = prompt.format(subject_data_json=subject_data_json)
        return self._call_with_retry(full_prompt, cache_prefix="subj_dos")

    def triage_data_gaps_for_issues(self, prompt: str, data_gaps: Dict[str, Any]) -> list:
        """
        AI Agent: Analyze data gaps and decide which warrant formal issues.

        This is an agentic AI method that:
        1. Perceives: Receives a summary of data gaps across categories
        2. Reasons: Uses Gemini to analyze severity and impact
        3. Decides: Returns a list of issues to create (or empty if none warranted)
        4. Each issue includes AI-generated rationale for transparency

        Args:
            prompt: The triage prompt template
            data_gaps: Dict with keys like 'missing_pages', 'lab_issues', etc.

        Returns:
            List of issue dicts ready for creation, or empty list if none warranted
        """
        if not self.is_available():
            return [{"error": "Gemini API not available. Please configure your API key."}]

        data_gaps_json = json.dumps(data_gaps, indent=2, sort_keys=True)
        full_prompt = prompt.replace("{data_gaps_json}", data_gaps_json)

        # Clear cache to ensure fresh analysis each time
        ckey = self._cache_key("triage", full_prompt)
        self._cache.pop(ckey, None)

        response_text = self._call_with_retry(
            full_prompt,
            temperature=0.3,  # Lower temperature for more consistent decisions
            max_output_tokens=4096,
            cache_prefix="triage",
        )

        if response_text.startswith("⚠️"):
            return [{"error": response_text}]

        try:
            # Extract JSON from response
            response_text = response_text.strip()
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()

            # Try to find JSON array boundaries
            if "[" in response_text:
                start_idx = response_text.find("[")
                # Find matching closing bracket
                bracket_count = 0
                end_idx = start_idx
                for i, char in enumerate(response_text[start_idx:], start_idx):
                    if char == "[":
                        bracket_count += 1
                    elif char == "]":
                        bracket_count -= 1
                        if bracket_count == 0:
                            end_idx = i + 1
                            break
                if end_idx > start_idx:
                    response_text = response_text[start_idx:end_idx]

            issues = json.loads(response_text)
            if not isinstance(issues, list):
                issues = [issues] if issues else []
            return issues

        except json.JSONDecodeError as e:
            # Fallback: Try to extract individual issue objects
            import re
            pattern = r'\{[^{}]*"study_id"[^{}]*\}'
            matches = re.findall(pattern, response_text, re.DOTALL)
            if matches:
                fallback_issues = []
                for m in matches[:5]:  # Limit to 5 issues
                    try:
                        obj = json.loads(m)
                        fallback_issues.append(obj)
                    except:
                        pass
                if fallback_issues:
                    return fallback_issues
            return [{"error": f"Failed to parse AI response: {str(e)}"}]
        except Exception as e:
            return [{"error": f"Triage failed: {str(e)}"}]
    
    def is_available(self) -> bool:
        """Check if the API is configured and available."""
        return self.api_key is not None and len(self.api_key) > 0 and self.client is not None


# ---------------------------------------------------------------------------
# Streamlit singleton — prevents re-creating the client on every rerun
# ---------------------------------------------------------------------------

def get_gemini_client() -> GeminiClient:
    """
    Return a single shared GeminiClient instance per Streamlit session.

    Uses ``st.cache_resource`` so the heavy ``genai.Client`` object (and its
    internal HTTP pool) is created only once, surviving Streamlit reruns.
    Falls back to a plain constructor outside of Streamlit.
    """
    try:
        import streamlit as st

        @st.cache_resource(show_spinner=False)
        def _singleton():
            return GeminiClient()

        return _singleton()
    except Exception:
        return GeminiClient()
