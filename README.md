# Tax Intake Validator

A lightweight Python tool that simulates tax client intake validation and operational triage during tax season.

---

## What this project does

- Reads incoming tax return data from a CSV file
- Validates required fields such as AGI and filing year
- Detects missing tax documents (W-2, K-1, 1099)
- Flags parsing errors, duplicate returns, and stuck processing
- Scans application logs for parsing and disk errors
- Generates a structured incident report with severity and remediation steps

---

## How to run

From the project directory, run:

python validate.py

This will:
- Print an incident summary in the terminal
- Generate an `incident_report.json` file

---

## Example incidents detected

- Missing client documents
- Invalid or non-numeric AGI values
- Duplicate return IDs
- Returns stuck in processing
- Parsing errors found in logs

---

## Why this matters

This project mirrors real-world workflows in tax automation platforms where operations teams must:

- Monitor intake quality
- Quickly triage failures during peak season
- Escalate clean, reproducible incidents to engineering
- Minimize customer impact through fast remediation

---

## Possible extensions

- Parse Windows Event Viewer logs (EVTX)
- Integrate with ticketing systems (Zendesk / GitHub Issues)
- Add alerting for high-severity incidents
- Automate safe remediation steps

---

## Tech stack

- Python 3
- CSV-based intake simulation
- Log scanning
- Git & GitHub
