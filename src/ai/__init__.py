# NEST 2.0 - AI Package
# Contains GenAI and Agentic AI modules powered by Google Gemini

from .gemini_client import GeminiClient, get_gemini_client
from .prompts import (
    SITE_SUMMARY_PROMPT, 
    SITE_SUMMARY_PROMPT_DETAILED,
    SUBJECT_PRIORITIZATION_PROMPT,
    NATURAL_LANGUAGE_QUERY_PROMPT,
    QUERY_RESPONSE_PROMPT,
    EXECUTIVE_SUMMARY_PROMPT,
    SUBJECT_DOSSIER_PROMPT,
    DATA_GAP_ISSUE_TRIAGE_PROMPT,
)
from .context_builders import build_site_context, build_site_context_from_dict

__all__ = [
    'GeminiClient',
    'get_gemini_client',
    'SITE_SUMMARY_PROMPT', 
    'SITE_SUMMARY_PROMPT_DETAILED',
    'SUBJECT_PRIORITIZATION_PROMPT',
    'NATURAL_LANGUAGE_QUERY_PROMPT',
    'QUERY_RESPONSE_PROMPT',
    'EXECUTIVE_SUMMARY_PROMPT',
    'SUBJECT_DOSSIER_PROMPT',
    'DATA_GAP_ISSUE_TRIAGE_PROMPT',
    'build_site_context',
    'build_site_context_from_dict'
]
