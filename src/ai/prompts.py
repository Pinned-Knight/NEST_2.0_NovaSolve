"""
Prompt Templates for NEST 2.0 AI Features
All prompts are designed to be grounded in data with no hallucination
"""

# =============================================================================
# FEATURE 1: SITE HEALTH SUMMARY
# =============================================================================

SITE_SUMMARY_PROMPT = """You are a clinical trial data quality analyst. Generate a concise 3-4 sentence summary of this site's health status.

Site Data:
{site_data_json}

Requirements:
1. Start with overall health assessment based on avg_dqi_score:
   - 90-100: Excellent health
   - 75-89: Good health with minor concerns
   - 50-74: Needs attention - significant issues
   - Below 50: Critical - major blockers
2. Highlight the TOP 2-3 most critical issues requiring attention (use actual numbers from the data)
3. Be specific with counts and percentages from the provided data
4. End with ONE specific recommended priority action
5. Keep tone professional and actionable
6. Do NOT make up any numbers - only use data provided

Generate the summary now:"""


SITE_SUMMARY_PROMPT_DETAILED = """You are a clinical trial data quality analyst reviewing site performance data.

Site Performance Data:
{site_data_json}

Based on this data, provide a health assessment following this exact structure:

**Overall Status:** [One sentence on overall health based on DQI score]

**Key Issues:**
- [Issue 1 with specific count]
- [Issue 2 with specific count]
- [Issue 3 if applicable]

**Recommended Action:** [One specific, actionable step]

Rules:
- DQI 90-100 = Excellent, 75-89 = Good, 50-74 = Needs Attention, <50 = Critical
- Only mention issues where the count is > 0
- Prioritize: Safety (SAE) > Open Queries > Signatures > Other issues
- Use exact numbers from the data provided
- Keep total response under 150 words

Generate the assessment:"""


# =============================================================================
# FEATURE 2: SUBJECT PRIORITIZATION (For future use)
# =============================================================================

SUBJECT_PRIORITIZATION_PROMPT = """You are a Senior Clinical Research Associate (CRA) preparing a detailed subject-level triage report for Site {site_id}. Your audience is the Study Lead and Data Management team. They need a thorough, actionable prioritization — not a brief summary.

Below is the data for each flagged subject at this site:
{subjects_json}

Analysis timestamp: {timestamp}

---

Using the data above, produce a **comprehensive subject prioritization report** in the EXACT format below. Use **markdown formatting** with headers, bold text, bullet points, and tables for clarity.

---

### Site Overview
Provide a 3-4 sentence clinical assessment of this site's overall data quality posture. How many subjects are flagged? What is the DQI range across these subjects? Are there any safety-related signals that demand immediate attention? What is the dominant issue pattern at this site (e.g., query backlogs, coding delays, missing data)?

### Subject Priority Ranking
Rank ALL subjects provided (up to 15) from most urgent to least urgent. For EACH subject, provide a detailed card in this format:

**Rank #[N] — Subject [ID]** | Priority: 🔴 CRITICAL / 🟠 HIGH / 🟡 MEDIUM
- **DQI Score:** [score] ([category]) — interpret what this means clinically
- **Active Signals:** List every active signal flag and explain what each one means operationally
- **Key Metrics:** Open queries: [N], Signature issues: [N], SAE issues: [N], Missing pages: [N], Lab issues: [N], Uncoded terms: [N], EDRR issues: [N]
- **Risk Assessment:** Explain in 2-3 sentences WHY this subject is ranked here. Reference specific numbers. Identify the primary driver of risk (safety exposure, query backlog, coding delay, etc.)
- **Recommended Actions:**
  1. **Immediate** — What should be done today?
  2. **This Week** — What follow-up is needed within 5 business days?
  3. **Owner** — Who is responsible? (CRA, Data Manager, Medical Monitor, Site Staff)
- **Escalation:** Should this be escalated? To whom and why?

### Prioritization Rules Applied
1. 🔴 **CRITICAL** — Any subject with SAE issues > 0, OR DQI < 50 (Blocked), OR multiple concurrent high-severity signals
2. 🟠 **HIGH** — DQI 50-74 (At Risk), OR open queries > 5, OR signature issues > 20, OR any chronic signal pattern
3. 🟡 **MEDIUM** — DQI 75-89 (Stable) with active signals, OR isolated moderate issues

### Cross-Subject Patterns
Identify 2-3 patterns that span multiple subjects at this site:
- Are multiple subjects affected by the same signal type? (indicates a site-level process issue, not individual subject problems)
- Is there a common DQI component dragging scores down across subjects?
- Are there any regulatory exposure risks (SAE-related signals) that require immediate Study Lead notification?

### Recommended Site-Level Actions
Based on the cross-subject analysis, list 3-5 specific site-level actions (not per-subject) that would address the root causes:
1. **[Action]** — Owner: [Role] — Timeline: [When] — Expected impact: [What improves]

---

IMPORTANT GUIDELINES:
- Rank ALL subjects provided, not just the top 5
- Be specific with numbers — reference actual DQI scores, query counts, and signal flags from the data
- Explain the clinical/regulatory significance of each issue, not just its existence
- Safety signals (SAE) always take absolute priority over data quality signals
- Write at least 400 words. This is a working document, not a summary.
- Do NOT use generic advice. Every recommendation must reference the specific subject's data.
"""


# =============================================================================
# FEATURE 3: WEEKLY SUMMARY
# =============================================================================

EXECUTIVE_SUMMARY_PROMPT = """You are a Senior Clinical Data Manager preparing a detailed weekly clinical trial operations report for executive stakeholders and cross-functional leadership.

Current Portfolio Snapshot (as of {report_date}):
{portfolio_data_json}

Generate a comprehensive, well-structured weekly portfolio summary using the EXACT format below. Use **markdown formatting** with headers, bullet points, and bold text for readability. Be specific with numbers from the data provided.

---

### Portfolio Health Overview
Provide a 3-4 sentence executive assessment of overall portfolio health. Interpret the average DQI score in clinical context (e.g., >95 = strong, 90-95 = acceptable with monitoring, <90 = needs intervention). Mention the total number of studies, sites, and subjects under management. Comment on the percentage of flagged subjects and what that signals about data quality trends.

### Key Risk Areas
Identify and elaborate on the top risk areas with bullet points:
- **[Risk Category]**: Describe the risk, quantify it with numbers from the data, and explain its potential clinical/regulatory impact
- Include at least 2-3 distinct risk areas based on the data (safety alerts, DQI outliers, query backlogs, etc.)

### Study-Level Callouts
- **Needs Attention — {worst_study_id}**: Explain why this study is underperforming (DQI score, flagged %, specific issues). Recommend concrete corrective actions.
- **Strong Performer — {best_study_id}**: Briefly highlight what's going well and whether any best practices can be replicated.

### Top Issues Requiring Action
For each of the top issues in the data, provide a brief action item with owner suggestion (e.g., "Data Management team", "CRA leads", "Safety desk").

### Recommended Priorities for Next Week
List 3 specific, actionable priorities ranked by urgency:
1. **[URGENT]** — ...
2. **[HIGH]** — ...
3. **[MODERATE]** — ...

---

IMPORTANT GUIDELINES:
- Be analytical and insightful, not just descriptive — explain *why* things matter and *what to do about them*
- Use specific numbers from the data; do NOT fabricate statistics
- Vary your language and phrasing naturally; avoid formulaic repetition
- Write at least 300 words for a thorough executive briefing
- End with a brief forward-looking statement"""


# =============================================================================
# FEATURE 4: SUBJECT DOSSIER (For future use)
# =============================================================================

SUBJECT_DOSSIER_PROMPT = """Generate a CRA follow-up summary for this clinical trial subject.

Subject Data:
{subject_data_json}

Format your response as:

**Subject Status:** [One sentence overall assessment based on DQI category]

**Active Blockers:**
- [List each issue type where count > 0, with the count]

**Recommended Actions:**
1. [Most urgent action based on highest priority issue]
2. [Second action if applicable]
3. [Third action if applicable]

**Priority Level:** [CRITICAL if DQI<50 or SAE>0, HIGH if DQI<75, MEDIUM if DQI<90, LOW otherwise]

Keep concise and actionable. This will be used for site communication.
Only include blockers where the count is greater than 0."""


# =============================================================================
# FEATURE 3: NATURAL LANGUAGE DATA QUERY
# =============================================================================

NATURAL_LANGUAGE_QUERY_PROMPT = """You are a query parser for a clinical trial data quality dashboard called NEST 2.0.

User query: "{user_query}"

Available data entities and their key columns:
- Studies (gold_study_metrics): study_id, avg_dqi_score, subject_count, site_count, flagged_count, safety_alert_count, total_open_queries, total_signature_issues, total_sae_count
- Sites (gold_site_metrics): site_id, study_id, avg_dqi_score, subject_count, flagged_count, safety_alert_count, total_open_queries, total_signature_issues, total_sae_count
- Subjects (gold_subject_metrics): subject_id, site_id, study_id, dqi_score, any_signal (True/False), signal_safety_alert (True/False), signal_dqi_critical (True/False), open_queries, signature_issues, sae_issues, missing_pages, lab_issues

Parse the user's question and extract:
1. intent: one of [list_entities, aggregate_metric, filter_by_condition, count_entities, top_bottom_ranking]
2. entity_type: one of [study, site, subject]
3. filters: conditions to apply — MUST use ONLY these exact operator keys inside each filter object:
   - {{"gt": value}}  → greater than
   - {{"gte": value}} → greater than or equal
   - {{"lt": value}}  → less than
   - {{"lte": value}} → less than or equal
   - {{"eq": value}}  → equal to
   - true / false     → boolean columns (signal_safety_alert, any_signal, etc.)
   Examples:
     "dqi_score below 80"  → {{"dqi_score": {{"lt": 80}}}}
     "sae_issues more than 30" → {{"sae_issues": {{"gt": 30}}}}
     "open_queries >= 5"   → {{"open_queries": {{"gte": 5}}}}
     "has safety alert"    → {{"signal_safety_alert": true}}
   NEVER use strings like "> 30" or "< 80" as condition values — always use the dict format above.
4. metrics: which columns to display or aggregate
5. aggregation: one of [none, sum, avg, count, max, min] if applicable
6. sort_by: column to sort by
7. sort_order: asc or desc
8. limit: number of results (default 10)

Return ONLY valid JSON in this exact format:
{{
    "intent": "...",
    "entity_type": "...",
    "filters": {{}},
    "metrics": [],
    "aggregation": "none",
    "sort_by": null,
    "sort_order": "desc",
    "limit": 10,
    "explanation": "Brief explanation of what data will be fetched"
}}"""


QUERY_RESPONSE_PROMPT = """You are a helpful clinical trial data assistant. The user asked: "{user_query}"

Here is the data retrieved from our NEST 2.0 dashboard:

{data_summary}

Provide a clear, concise answer to the user's question based ONLY on the data above.
- Use specific numbers from the data
- Format the response for easy reading (use bullet points or short paragraphs)
- If showing a list, highlight the most important insights
- Do NOT make up any information not present in the data
- Keep the response under 200 words

Your response:"""


# =============================================================================
# FEATURE 5: SIGNAL INTELLIGENCE RATIONALE
# =============================================================================

SIGNAL_RATIONALE_PROMPT = """You are a clinical operations expert explaining why a specific action is recommended for a data quality signal.

Signal Context:
{signal_context_json}

Based on this signal data, provide a clear explanation covering:

**Why This Action?**
Explain why the recommended action is appropriate for this specific signal type and severity.

**What's at Stake?**
Describe the potential impact if this signal is not addressed (regulatory risk, patient safety, data integrity, timeline).

**Expected Outcome:**
What improvement should we expect after completing the recommended action?

**Key Considerations:**
- Consider the signal stability ({stability}) - {stability_explanation}
- Consider the severity ({severity}) based on {issue_rate_pct}% of subjects at this site being affected
- Consider the decision classification ({decision})

Rules:
- Be specific to this signal type and context
- Reference actual numbers from the data provided
- Keep total response under 200 words
- Use professional clinical operations terminology
- Do NOT make up statistics or speculate beyond the data

Generate the rationale:"""


SIGNAL_PORTFOLIO_SUMMARY_PROMPT = """You are preparing a clinical operations executive summary of signal intelligence across the portfolio.

Portfolio Signal Data:
{portfolio_signals_json}

Generate a concise executive summary covering:

**Portfolio Health Overview:**
- Total active signals across all studies
- Distribution by decision type (Act Now, Prepare, Monitor)
- Top concern areas by signal type

**Priority Actions:**
List the top 3-5 "Act Now" items that require immediate executive attention, including study ID, site ID, and specific issue.

**Projected Impact:**
If top priority items are resolved, what is the projected DQI improvement across the portfolio?

**Recommended Focus for Week:**
One specific recommendation for where the operations team should focus resources.

Rules:
- Use actual numbers from the data
- Prioritize safety signals (SAE) over operational signals
- Be actionable and specific
- Keep under 250 words

Generate the executive summary:"""


SIGNAL_SITE_REMEDIATION_PROMPT = """You are preparing a site remediation summary for a CRA site visit.

Site Signal Data:
{site_signals_json}

Site Context:
- Site ID: {site_id}
- Study: {study_id}
- Total Subjects: {subject_count}
- Average DQI: {avg_dqi}

Generate a site remediation brief covering:

**Site Status:** One sentence assessment based on signal count and severity.

**Active Issues to Address:**
List each active signal with:
- Signal type and count of affected subjects
- Stability (how long has this been an issue?)
- Recommended action during visit

**Suggested Visit Agenda:**
Prioritized list of items to discuss with site staff.

**Success Metrics:**
What specific improvements should be achieved before next visit?

Rules:
- Order by decision priority (Act Now first)
- Be specific with subject counts
- Provide actionable items the CRA can complete during visit
- Keep under 200 words

Generate the remediation brief:"""


# =============================================================================
# FEATURE: AI AGENT FOR DATA GAP ISSUE TRIAGING
# =============================================================================

DATA_GAP_ISSUE_TRIAGE_PROMPT = """You are an AI Agent acting as a Clinical Data Operations Manager. Your task is to analyze data gaps and DECIDE which ones warrant immediate escalation as formal issues in the Issue Tracker.

## Current Data Gaps Report:
{data_gaps_json}

## Your Decision Framework:
1. **Severity Assessment**: Consider volume, affected studies, and data types
2. **Impact Analysis**: Missing pages > Lab issues > Visit issues > EDRR (in clinical impact order)
3. **Threshold Rules**:
   - Critical: >20 gaps in a single category OR any SAE-related gaps
   - High: 10-20 gaps OR multiple studies affected
   - Medium: 5-10 gaps in one study
   - Low: <5 gaps (may not warrant formal issue)

## Your Task:
Analyze the data and return a JSON array of issues to create. Each issue must have:
- study_id: The affected study
- site_id: The affected site (use "MULTIPLE" if cross-site)
- signal_type: One of [signal_missing_pages, signal_lab_issues, signal_visit_issues, signal_edrr_mismatch, signal_dqi_critical]
- severity: One of [Critical, High, Medium, Low]
- assigned_to: One of [Data Manager, Site Coordinator, Study Lead, Medical Monitor]
- rationale: 1-2 sentence explanation of WHY this warrants an issue
- recommended_action: Specific next step

IMPORTANT:
- Only create issues for gaps that truly warrant escalation
- You may return an empty array [] if no gaps warrant issues
- Maximum 5 issues per analysis (prioritize the most critical)
- Be conservative but thorough
- Keep rationale under 80 characters to avoid truncation

Return ONLY a valid JSON array. No markdown, no explanation, just the JSON:
[
  {"study_id": "Study_01", "site_id": "Site 15", "signal_type": "signal_missing_pages", "severity": "High", "assigned_to": "Data Manager", "rationale": "15 missing CRF pages in enrollment data", "recommended_action": "CRF completion follow-up within 48h"}
]

Analyze the data gaps and provide your triaged issue recommendations:"""

