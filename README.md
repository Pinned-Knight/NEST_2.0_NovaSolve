# NEST 2.0 — Clinical Trial Data Intelligence Platform

An **Operational Intelligence and Governance System** for clinical trials that transforms fragmented data snapshots into explainable, deterministic governance decisions.

**57,997 subjects · 23 studies · 3,424 sites · 991K+ rows · 12-page dashboard**

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Solution Overview](#solution-overview)
- [Technology Stack](#technology-stack)
- [Getting Started](#getting-started)
- [Data Processing Pipeline](#data-processing-pipeline)
- [Dashboard Pages](#dashboard-pages)
- [Key Features](#key-features)
- [Project Structure](#project-structure)
- [Results & Impact](#results--impact)

---

## Problem Statement

Clinical trials generate **massive volumes of heterogeneous data** across multiple independent systems. This creates:

- **Data Silos** — EDC systems, lab reports, site metrics, and monitoring logs operate independently
- **Delayed Detection** — Operational bottlenecks (missing visits, unresolved queries, safety delays) are identified too late
- **Alert Fatigue** — Systems flag 21,000+ signal instances but don't explain severity, stability, or what to do
- **No Governance Architecture** — Traditional dashboards display data; they don't drive governance decisions
- **Manual Processes** — Heavy reliance on static reports and manual triage
- **Fragmented Communication** — Inefficient coordination between CTMs, CRAs, and investigational sites

**Result**: Increased cycle times, higher regulatory risk, and reduced confidence in data readiness.

---

## Solution Overview

NEST 2.0 transforms **9 distinct data sources across 23 studies** (207 Excel files, 991K+ rows) into an integrated, insight-driven platform with:

- **Medallion Architecture** (Bronze → Silver → Gold) for data harmonization
- **Data Quality Index (DQI)** — 8-component weighted scoring at subject, site, and study levels
- **Signal Intelligence** — Enriches binary signals with stability, risk context, and deterministic action plans
- **Intervention Priority Engine** — 2-axis governance model (Data Readiness × Risk Level) producing 4 priority tiers
- **AI-Powered Insights** — Google Gemini 2.5 Flash for summaries, prioritization, and natural language querying
- **Collaboration & Issue Tracking** — Automated issue detection, SLA enforcement, and role-based workflows
- **Interactive Dashboard** — 12 specialized pages for different stakeholder roles

---

## Technology Stack

| Layer | Technologies |
|-------|-------------|
| **Frontend** | Streamlit, Plotly |
| **Data Engineering** | Pandas, NumPy, PyArrow (Parquet), Medallion Architecture |
| **AI/LLM** | Google Gen AI SDK (`google-genai`), Gemini 2.5 Flash / 2.5 Flash Lite |
| **Storage** | Parquet files (Bronze / Silver / Gold / Collaboration layers) |
| **Configuration** | PyYAML |
| **Language** | Python 3.10+ |

---

## Getting Started

### Prerequisites

- **Python 3.10** or higher
- **Google Gemini API key** (free tier — required only for AI features; the dashboard works without it)

### Installation

1. **Clone the repository** (or extract the submission ZIP):
   ```bash
   git clone https://github.com/Pinned-Knight/NEST_2.0_NovaSolve.git
   cd NEST_2.0_NovaSolve
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv venv

   # Windows
   .\venv\Scripts\activate

   # macOS / Linux
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

### Configure the Gemini API Key (for AI features)

AI features (site summaries, subject prioritization, natural language queries, executive summaries) require a Google Gemini API key. The application reads the key exclusively from **Streamlit secrets**.

Create the secrets file at `.streamlit/secrets.toml`:

```toml
GEMINI_API_KEY = "your-gemini-api-key-here"
```

> **Note**: If no API key is configured, the dashboard will still function fully — all non-AI pages and features work without it. AI buttons will display a configuration message instead of generating content.

### Launch the Dashboard

**All processed data (Bronze, Silver, Gold, Collaboration) is already included in the repository.** You can launch the dashboard immediately without running any pipeline scripts:

```bash
streamlit run streamlit_app.py
```

The dashboard opens in your browser at `http://localhost:8501`.

### Regenerate Data from Source (Optional)

If you want to regenerate the data layers from the raw Excel source files, execute the full pipeline in order:

```bash
# Step 1: Ingest raw Excel files → Bronze layer (Parquet)
python run_bronze_ingestion.py

# Step 2: Normalize and harmonize → Silver layer (star schema)
python run_silver_transformation.py

# Step 3: Compute DQI scores & signal flags → Gold layer
python run_gold_transformation.py

# Step 4: Enrich signals with stability, severity, action plans
python run_signal_intelligence.py

# Step 5: Compute governance priorities (Data Readiness × Risk)
python run_intervention_priority.py

# Step 6: Auto-detect and create/resolve issues from signals
python run_auto_issue_detection.py

# Step 7: Generate governance-driven issues with SLA tracking
python run_governance_workflow.py
```

**Pipeline output locations**:
| Layer | Directory | Contents |
|-------|-----------|----------|
| Bronze | `data/bronze/` | 207 Parquet files (991,158 rows) |
| Silver | `data/silver/` | 11 Parquet files (1,050,773 rows) |
| Gold | `data/gold/` | 3 Parquet files (61,444 rows) |
| Collaboration | `data/collaboration/` | Enriched signals, governance state, issues |

> **Source data**: Raw Excel files are located in `Data for problem Statement 1/NEST 2.0 Data files_Anonymized/`.

---

## Data Processing Pipeline

NEST 2.0 implements a **7-stage pipeline** following the Medallion Architecture:

### 1. Bronze Layer — Raw Data Ingestion

**Script**: `run_bronze_ingestion.py` · **Module**: `src/ingestion/`

Ingests all 9 Excel file types across 23 studies without modification.

- **File Discovery**: Regex-based pattern matching handles inconsistent naming across studies
- **Excel Loading**: Multi-row header flattening (EDC Metrics), multi-sheet handling (SAE Dashboard DM + Safety tabs), mixed-type column conversion
- **Metadata Injection**: Adds `_study_id`, `_source_file`, `_file_type`, `_ingestion_timestamp` to every record

**Data Sources** (207 files, 991,158 rows):
| # | File Type | Purpose | Rows |
|---|-----------|---------|------|
| 1 | EDC Metrics | Subject-level operational metrics, queries, signatures | 58,043 |
| 2 | Visit Tracker | Missing visits and days outstanding | 3,102 |
| 3 | Missing Lab | Lab data gaps (names, ranges, units) | 20,669 |
| 4 | SAE Dashboard | Serious Adverse Event discrepancies | 26,870 |
| 5 | Inactivated Forms | Cancelled pages and records | 66,884 |
| 6 | Missing Pages | Missing CRF pages at visit level | 6,116 |
| 7 | EDRR | Third-party reconciliation issues | 893 |
| 8 | MedDRA Coding | Medical term coding status | 498,393 |
| 9 | WHODrug Coding | Medication coding status | 310,188 |

### 2. Silver Layer — Data Standardization

**Script**: `run_silver_transformation.py` · **Module**: `src/transformation/bronze_to_silver.py`

Normalizes and harmonizes data into a consistent star schema.

- **Identifier Standardization**: Maps `Subject ID` / `Patient ID` / `SubjectName` → `subject_id`; creates composite keys (`subject_key = study_id + "_" + subject_id`)
- **Column Harmonization**: `COLUMN_MAPPINGS` dictionary resolves 9 different naming conventions into canonical column names

**Output** — 11 tables (3 dimensions + 8 facts), 1,050,773 rows:

```
Dimensions:
  dim_study (23 rows)          dim_site (3,424 rows)       dim_subject (57,997 rows)

Facts:
  fact_coding (808,581)        fact_inactivated (66,829)   fact_edc_quality (57,997)
  fact_sae (26,870)            fact_lab_issues (20,669)    fact_missing_pages (5,897)
  fact_visits (1,595)          fact_edrr (891)
```

### 3. Gold Layer — Metrics & Analytics

**Script**: `run_gold_transformation.py` · **Module**: `src/transformation/silver_to_gold.py`

Computes per-subject DQI scores and generates actionable signal flags.

**DQI Formula**: `DQI = 100 − Σ(Weight × Penalty)` where `Penalty = min(actual / threshold, 1) × 100`

| Component | Weight | Threshold | Rationale |
|-----------|--------|-----------|-----------|
| Open Queries | 20% | 6 | Data queries require resolution |
| Signature Issues | 20% | 25 | CRF signing compliance |
| SAE Issues | 15% | 10 | Patient safety — critical |
| Missing Pages | 10% | 6 | Data completeness |
| Missing Visits | 10% | 2 | Protocol compliance |
| Lab Issues | 10% | 70 | Lab data quality |
| Uncoded Terms | 10% | 5 | Coding completeness |
| EDRR Issues | 5% | 1 | Third-party reconciliation |

**10 Signal Flags**: `signal_safety_alert`, `signal_high_open_queries`, `signal_overdue_signatures`, `signal_visit_compliance_risk`, `signal_page_completion_risk`, `signal_lab_data_gap`, `signal_coding_backlog`, `signal_edrr_block`, `signal_dqi_critical`, `signal_dqi_needs_attention`

**Output**: `gold_subject_metrics` (57,997 rows), `gold_site_metrics` (3,424 rows), `gold_study_metrics` (23 rows)

### 4. Signal Intelligence — Contextual Signal Enrichment

**Script**: `run_signal_intelligence.py` · **Module**: `src/transformation/signal_intelligence.py`

Transforms binary signal flags into enriched, actionable recommendations via 5 processing stages:

1. **Stability Classification**: Emerging (<7 days) → Persistent (7–30 days) → Chronic (>30 days)
2. **Risk Context**: Site-proportional severity via issue rate percentage
3. **Decision Classification**: Deterministic rules → Act Now / Prepare / Monitor
4. **Action Plan Mapping**: Each signal type maps to a specific owner, action, timeline, and escalation path
5. **DQI Impact Simulation**: Projects honest DQI recovery potential if signal is resolved

**Output**: `enriched_signals.parquet` (21,638 rows) + `signal_history.parquet` (append-only aging)

### 5. Intervention Priority — Governance Decision Engine

**Script**: `run_intervention_priority.py` · **Module**: `src/transformation/intervention_priority.py`

Combines Data Readiness (from DQI) × Risk Level (from signals) into a **deterministic governance decision** via a 4×4 priority matrix.

| | Low Risk | Medium Risk | High Risk | Critical Risk |
|---|---------|------------|-----------|--------------|
| **Ready** (DQI ≥ 90) | Routine | Routine | Proactive | Immediate |
| **Stable** (75–89) | Routine | Watchlist | Proactive | Immediate |
| **At Risk** (50–74) | Watchlist | Proactive | Immediate | Immediate |
| **Blocked** (< 50) | Proactive | Immediate | Immediate | Immediate |

**Design Principle**: DQI and Risk are kept as **separate axes** — never merged into a composite score. This preserves traceability and prevents dangerous signals from hiding behind high DQI.

**Output**: `governance_state.parquet` (57,997 rows, 40 columns) — includes 8 deterministic explainability fields per subject, assigned owner, SLA hours, and projected DQI improvement.

### 6–7. Collaboration Layer — Issue Tracking & Governance Workflow

**Scripts**: `run_auto_issue_detection.py`, `run_governance_workflow.py` · **Module**: `src/collaboration/`

- **Auto-Issue Detection**: Scans governance state, creates issues for flagged subjects, auto-resolves when priority drops
- **Governance Workflow**: Enforces SLA compliance (24h / 72h / 168h by priority tier), tracks acknowledgment, manages role-based assignment
- **Storage**: Parquet-based (no database required), complete audit trail

**Configuration**: `config/collaboration_config.yaml` — roles, signal-to-role mappings, severity levels, SLA definitions, action plans

---

## Dashboard Pages

NEST 2.0 provides a **12-page interactive dashboard** built with Streamlit:

### Core Drill-Down Hierarchy

| # | Page | Role | Key Features |
|---|------|------|-------------|
| 1 | **Command Center** | Study Leads, Management | Portfolio KPIs, AI executive summary, study health matrix, critical alerts |
| 2 | **Study Deep Dive** | Study Leads, Data Managers | Per-study analysis, site comparison, DQI distribution, signal breakdown |
| 3 | **Site Explorer** | CRAs, Site Coordinators | Site performance, AI subject prioritization, subject cards grid |
| 4 | **Subject 360°** | All roles | Complete subject dossier, DQI breakdown, active signals, multi-layer data access (Gold + Silver) |

### Domain-Specific Pages

| # | Page | Role | Key Features |
|---|------|------|-------------|
| 5 | **SAE Tracker** | Safety Team | Cross-study SAE discrepancy browser, DM vs Safety comparison |
| 6 | **Query & Signature Monitor** | Data Managers, CRAs | Query flow analysis, signature compliance tracking |
| 7 | **Data Gaps Explorer** | Data Managers | Missing pages, visits, lab gaps, EDRR issues, AI-powered issue triage |
| 8 | **Coding Backlog** | Medical Coders | MedDRA/WHODrug coding status, multi-layer view (Silver + Bronze) |

### AI, Governance & Collaboration

| # | Page | Role | Key Features |
|---|------|------|-------------|
| 9 | **AI Assistant** | All roles | Natural language querying, context-aware insights |
| 9 | **Issue Tracker** | All roles | Issue management, SLA tracking, notes, role-based filtering |
| 10 | **Signal Intelligence** | Clinical Operations | Signal stability/severity/decision, action plans (Executive / CRA / Data Manager tabs) |
| 11 | **Intervention Priority** | Portfolio Management | 2-axis governance heatmap, priority matrix, "What-If" DQI simulation |

**Navigation**: 4-click drill-down from portfolio overview → individual CRF record. Session state preserves context across pages.

---

## Key Features

### Data Quality Index (DQI)
- **8-component weighted formula** — transparent, auditable scoring
- **Multi-level aggregation** — subject, site, and study levels
- **Color-coded categories** — Excellent (≥90), Good (75–89), Needs Attention (50–74), Critical (<50)

### Signal Intelligence
- **Stability Classification** — Emerging / Persistent / Chronic based on signal age
- **Site-Proportional Severity** — same signal rated differently at 2-person vs 200-person site
- **Deterministic Decision Classification** — Act Now / Prepare / Monitor (no AI, no ML — pure rules)
- **DQI Impact Simulation** — projects honest recovery potential per signal

### Intervention Priority Engine
- **2-Axis Governance Model** — Data Readiness × Risk Level (never merged)
- **4 Priority Tiers** — Immediate Action Required (24h) / Proactive Correction (72h) / Watchlist (168h) / Routine Monitoring
- **8 Explainability Fields** — deterministic text explaining why the priority was assigned, what's at stake, who owns it, and what to do
- **Safety Override** — SAE signals unconditionally escalate to Critical (ICH E6(R2) compliance)

### AI-Powered Insights (Gemini 2.5 Flash)
- **Executive Summaries** — AI-generated portfolio overview for leadership meetings
- **Site Health Assessment** — context-aware evaluation with recommendations
- **Subject Prioritization** — ranks flagged subjects by urgency with specific actions
- **CRA Dossier Generation** — follow-up briefing with status, blockers, next steps
- **Intelligent Issue Triage** — AI reasons about which data gaps warrant formal issues
- **Natural Language Querying** — ask questions in plain English

### Collaboration & Governance Workflow
- **Automated issue detection** with governance-driven severity assignment
- **SLA enforcement** — countdown timers per priority tier
- **Auto-resolution** when subject priority drops to Routine
- **Role-based assignment** — auto-assigns to Safety Team, Data Management, CRA, etc.
- **Audit trail** — complete history of status changes, notes, and assignments

---

## Project Structure

```
.streamlit/                       # Streamlit configuration (secrets.toml)
config/                           # Configuration files
  ├── schema_definitions.yaml     #   Expected column schemas for all 9 file types
  └── collaboration_config.yaml   #   Roles, SLAs, signal mappings, action plans
data/                             # Data Lake (Medallion Architecture) — pre-generated
  ├── bronze/                     #   207 Parquet files (raw, immutable)
  ├── silver/                     #   11 Parquet files (normalized star schema)
  ├── gold/                       #   3 Parquet files (DQI, signals, aggregations)
  └── collaboration/              #   Enriched signals, governance state, issues
pages/                            # Dashboard pages (12 Streamlit pages)
  ├── 1_Command_Center.py
  ├── 2_Study_Deep_Dive.py
  ├── 3_Site_Explorer.py
  ├── 4_Subject_360.py
  ├── 5_SAE_Tracker.py
  ├── 6_Query_Signature.py
  ├── 7_Data_Gaps.py
  ├── 8_Coding_Backlog.py
  ├── 9_AI_Assistant.py
  ├── 9_Issue_Tracker.py
  ├── 10_Signal_Intelligence.py
  └── 11_Intervention_Priority.py
src/                              # Source code
  ├── ai/                         #   Gemini client, prompts, context builders
  ├── collaboration/              #   Issue manager, auto-issue detector
  ├── ingestion/                  #   File discovery, Excel loaders
  ├── transformation/             #   Bronze→Silver, Silver→Gold, Signal Intel, Priority Engine
  ├── utils/                      #   Shared utilities
  └── visualization/              #   Charts, filters, KPI cards, data loaders, navigation
streamlit_app.py                  # Main application entry point
run_bronze_ingestion.py           # Pipeline: Raw Excel → Bronze (Parquet)
run_silver_transformation.py      # Pipeline: Bronze → Silver (star schema)
run_gold_transformation.py        # Pipeline: Silver → Gold (DQI + signals)
run_signal_intelligence.py        # Pipeline: Signals → Enriched signals
run_intervention_priority.py      # Pipeline: DQI + Signals → Governance state
run_auto_issue_detection.py       # Pipeline: Signals → Issue tracking
run_governance_workflow.py        # Pipeline: Governance → SLA-tracked issues
requirements.txt                  # Python dependencies
```

---

## Results & Impact

### Data Processing
| Metric | Value |
|--------|-------|
| Raw files ingested | 207 Excel files across 9 types |
| Total rows processed | 991,158 (Bronze) → 1,050,773 (Silver) → 61,444 (Gold) |
| Subjects analyzed | 57,997 |
| Studies covered | 23 |
| Sites covered | 3,424 |

### Data Quality
| DQI Category | Subjects | Percentage |
|-------------|----------|------------|
| Excellent (≥ 90) | 55,041 | 94.9% |
| Good (75–89) | 2,709 | 4.7% |
| Needs Attention (50–74) | 238 | 0.4% |
| Critical (< 50) | 9 | < 0.1% |

### Governance
| Priority Tier | Subjects | Percentage | SLA |
|--------------|----------|------------|-----|
| Immediate Action Required | 5,821 | 10.0% | 24 hours |
| Proactive Correction | 700 | 1.2% | 72 hours |
| Watchlist | 2,475 | 4.3% | 168 hours |
| Routine Monitoring | 49,001 | 84.5% | — |

### Operational Efficiency
- **Automated issue detection** eliminates manual signal review
- **AI prioritization** focuses CRA effort on highest-risk subjects
- **4-click drill-down** from portfolio overview to individual CRF record
- **Natural language queries** democratize data access across all roles
