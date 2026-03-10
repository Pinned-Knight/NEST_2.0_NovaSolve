# Data Directory

This directory contains the Medallion Architecture data layers:

- **bronze/**: Raw ingested data (Parquet format)
- **silver/**: Cleaned and normalized tables
- **gold/**: Analytics-ready aggregated metrics
- **collaboration/**: Issue tracking data

## Running the Pipeline

```bash
# 1. Ingest raw data
python run_bronze_ingestion.py

# 2. Transform to Silver
python run_silver_transformation.py

# 3. Create Gold metrics
python run_gold_transformation.py

# 4. Detect and track issues
python run_auto_issue_detection.py

# 5. Launch dashboard
streamlit run streamlit_app.py
```

## Note

The actual data files are not included in this submission due to size.
Run the pipeline scripts to generate them from the source Excel files.
