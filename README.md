# NovaMart – Automated ETL Pipeline Development and Troubleshooting

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![Pandas](https://img.shields.io/badge/Pandas-Data%20Processing-150458?logo=pandas)
![MySQL](https://img.shields.io/badge/MySQL-Database-4479A1?logo=mysql)
![Status](https://img.shields.io/badge/Project-In%20Development-orange)
![Hackathon](https://img.shields.io/badge/HCL-Model%20Hackathon-red)

## Project Overview

**NovaMart Automated ETL Pipeline** is a data engineering project developed as part of the HCL Model Hackathon – Day 04.

NovaMart is a retail company receiving daily sales data from multiple sources, including its website, mobile application, and physical stores.

The objective is to develop a reliable, automated and fault-tolerant ETL pipeline that extracts data from multiple CSV files, validates incoming records, transforms and standardises data, loads processed information into a MySQL data warehouse, and generates reconciliation and reporting outputs.

The pipeline is designed to handle common data engineering challenges such as duplicate records, invalid data, broken references, partial loads, database connectivity failures and safe pipeline recovery.

## Project Objectives

- Extract and profile multiple source CSV files.
- Validate incoming records against defined business rules.
- Separate valid records from rejected records with rejection reasons.
- Clean, standardise and transform data using Python and Pandas.
- Load processed data into a MySQL data warehouse.
- Maintain detailed ETL execution logs and run statistics.
- Implement duplicate prevention and incremental data loading.
- Support safe recovery from failed or partially completed runs.
- Generate data quality scorecards and reconciliation reports.
- Perform post-load verification using SQL queries.

## ETL Pipeline Architecture

```text
       SOURCE CSV FILES
              |
              v
       DATA EXTRACTION
              |
              v
       DATA PROFILING
              |
              v
       DATA VALIDATION
          /       \
         /         \
   VALID DATA    REJECTED DATA
         |            |
         v            v
  TRANSFORMATION   REJECT REPORT
         |
         v
    DATA LOADING
         |
         v
   MYSQL WAREHOUSE
         |
         v
  RECONCILIATION
         |
         v
  QUALITY SCORECARD
         |
         v
  REPORTING DATASET
```

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | ETL pipeline development |
| Pandas | Data cleaning and transformation |
| NumPy | Numerical operations |
| MySQL | Data warehouse |
| SQL | Database design and reporting |
| MySQL Connector | Python–MySQL connectivity |
| Pytest | Automated testing |
| Git & GitHub | Version control and collaboration |
| Power BI | Dashboard and visualisation |

## Source Datasets

The project uses four primary CSV datasets.

| Dataset | Important Columns |
|---|---|
| sales_orders.csv | order_id, order_date, customer_id, product_id, quantity, unit_price, discount, store_id |
| customers.csv | customer_id, customer_name, email, city, registration_date |
| products.csv | product_id, product_name, category, standard_price, active_flag |
| stores.csv | store_id, store_name, city, region |

Each source dataset will contain at least 30–50 realistic sample records for pipeline development and testing.

## Business Rules and Data Validation

The pipeline implements the following business rules:

1. `order_id` must be present and unique in the final sales dataset.
2. Customer, product and store IDs must match their respective master datasets.
3. Quantity must be a positive whole number.
4. Unit price must be greater than zero.
5. Discount must be non-negative and must not exceed the gross line amount.
6. Order dates must be valid.
7. Unknown or inactive products must be flagged for review.
8. Invalid records must be separated and stored with rejection reasons.

### Business Calculations

**Gross Amount**

```text
gross_amount = quantity × unit_price
```

**Net Sales**

```text
net_sales = gross_amount - discount
```

## Project Structure

```text
HCL-NovaMart-Automated-ETL-Pipeline/
│
├── data/
│   ├── raw/
│   ├── processed/
│   ├── rejected/
│   └── sample_batches/
│
├── src/
│   ├── extraction/
│   │   └── extract.py
│   ├── transformation/
│   │   └── transform.py
│   ├── validation/
│   │   └── validate.py
│   ├── database/
│   │   └── connection.py
│   ├── loading/
│   │   └── load.py
│   ├── monitoring/
│   │   └── logger.py
│   └── main.py
│
├── sql/
│   ├── 01_create_database.sql
│   ├── 02_create_tables.sql
│   └── 03_reporting_queries.sql
│
├── config/
│   └── config.example.json
│
├── reports/
│   ├── profiling/
│   ├── reconciliation/
│   ├── quality_scorecard/
│   └── run_logs/
│
├── tests/
├── docs/
│   ├── architecture.md
│   └── troubleshooting.md
│
├── requirements.txt
├── .gitignore
└── README.md
```

## ETL Pipeline Execution

### 1. Clone the Repository

```bash
git clone https://github.com/Karuneesh321/HCL-NovaMart-Automated-ETL-Pipeline.git

cd HCL-NovaMart-Automated-ETL-Pipeline
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a local `.env` file containing your MySQL credentials.

```env
DB_HOST=localhost
DB_PORT=3306
DB_NAME=NovaMart_ETL_DB
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
```

Never commit the `.env` file or actual database credentials.

### 5. Configure the Pipeline

Update `config/config.example.json` with the required file paths, batch settings and database configuration. Keep the example configuration free of secrets.

### 6. Run the Pipeline

```bash
python -m src.main
```

*Execution commands and configuration will be finalised as the pipeline modules are implemented.*

## Pipeline Monitoring and Recovery

The pipeline is designed to support:

- Unique run ID generation.
- Start time and end time tracking.
- Execution duration and run status.
- Source, valid, rejected and loaded row counts.
- Error details and exception logging.
- Duplicate-load detection.
- Incremental processing of new records.
- Safe reprocessing after partial failures.

### Run Status

| Status | Description |
|---|---|
| SUCCESS | Pipeline completed successfully |
| PARTIAL_SUCCESS | Pipeline completed with rejected or incomplete records |
| FAILED | Pipeline execution failed |

## Data Quality and Reconciliation

A data quality scorecard will track:

- Total source records.
- Valid records.
- Rejected records.
- Duplicate records.
- Missing mandatory values.
- Percentage of valid records.
- Source-to-target reconciliation.

The project will also include post-load SQL verification for duplicate order IDs, invalid references, positive quantities and non-negative sales totals.

## Failure Injection and Troubleshooting

The pipeline will be tested against the following simulated incidents:

| Incident | Failure Scenario |
|---|---|
| INC-01 | Missing required field |
| INC-02 | Incorrect data type |
| INC-03 | Duplicate delivery |
| INC-04 | Broken master-data reference |
| INC-05 | Database unavailable |
| INC-06 | Partial database load |
| INC-07 | Incorrect sales totals |
| INC-08 | Invalid date |
| INC-09 | Empty input file |
| INC-10 | Missing execution log details |

Each incident will be diagnosed, corrected and documented with supporting execution evidence.

## Team Responsibilities

| Team Member | Responsibility | GitHub Branch |
|---|---|---|
| Karunesh | Python ETL Development, Data Transformation and Final Integration | `feature/python-etl` |
| Deekshith | Data Validation, QA and Testing | `feature/validation-qa` |
| Prajana BR | MySQL Database Design and Engineering | `feature/database-engineering` |
| Ankit | Power BI Dashboard and Visualisations | `feature/powerbi-dashboard` |
| Khushi | Data Analysis, Reconciliation and Quality Scorecard | `feature/data-reconciliation` |

## Git Collaboration Workflow

All team members must work on their assigned feature branches.

```bash
git switch main
git pull origin main

git switch -c feature/your-assigned-branch
```

Commit and push changes:

```bash
git add .
git commit -m "Describe your changes"
git push -u origin feature/your-assigned-branch
```

Submit a Pull Request to merge completed work into `main`.

**Direct pushes to the main branch are not permitted.**

## Final Project Deliverables

- Complete Python ETL pipeline source code.
- Input, processed and rejected CSV datasets.
- MySQL database creation and table scripts.
- ETL execution logs and rejected-record reports.
- Data profiling and transformation outputs.
- Reconciliation reports and quality scorecards.
- SQL reporting and validation queries.
- Duplicate prevention and incremental loading demonstration.
- Failure simulation and recovery evidence.
- Architecture documentation and workflow diagram.
- Project README and setup instructions.
- Team demonstration and individual contribution reports.

## Project Information

**Event:** HCL Model Hackathon – Day 04

**Challenge:** Automated ETL Pipeline Development and Troubleshooting

**Project:** NovaMart Automated ETL Pipeline

**Repository:** [HCL-NovaMart-Automated-ETL-Pipeline](https://github.com/Karuneesh321/HCL-NovaMart-Automated-ETL-Pipeline)

**Primary Technologies:** Python, Pandas, MySQL and SQL

---

*Developed collaboratively as part of the HCL Model Hackathon.*
