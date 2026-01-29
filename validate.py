import csv
import json
import argparse
import time
import shutil
from collections import defaultdict
from datetime import datetime

DEFAULT_CSV = "tax_returns.csv"
DEFAULT_LOG = "sample_logs/app.log"
OUT_JSON = "incident_report.json"

# thresholds
STUCK_SECONDS = 3600  # 1 hour by default
DISK_WARNING_PCT = 15.0

REQUIRED_FIELDS = ["return_id", "filing_year", "agi"]
DOC_FIELDS = ["has_w2", "has_k1", "has_1099"]


def load_csv(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows


def check_disk(path="/"):
    try:
        total, used, free = shutil.disk_usage(path)
        return (free / total) * 100
    except Exception:
        return 100.0


def scan_log_for_errors(log_path):
    findings = []
    try:
        with open(log_path, encoding="utf-8") as f:
            for line in f:
                if "PARSE_ERROR" in line or "Failed to parse" in line or "Disk full" in line:
                    findings.append(line.strip())
    except FileNotFoundError:
        pass
    return findings


def build_incident(kind, title, severity, details):
    return {
        "kind": kind,
        "title": title,
        "severity": severity,
        "details": details,
        "suggested_remediation": remediation_for(kind),
        "detected_at": int(time.time()),
    }


def remediation_for(kind):
    mapping = {
        "service_down": ["Check service on host", "Restart service if safe", "Check recent deploys"],
        "disk_low": ["Free up disk, rotate logs", "Archive logs to S3", "Pause noncritical jobs"],
        "missing_docs": ["Contact client to request missing files", "Escalate if SLA impacted"],
        "parse_error": ["Attach the failing file to ticket", "Collect sample for engineering"],
        "stuck": ["Inspect worker logs", "Restart worker or requeue job"],
        "duplicate": ["Investigate data source", "Deduplicate and reprocess"],
        "missing_field": ["Request missing data from client", "Validate upstream exporter"],
        "log_error": ["Collect log lines and attach to ticket", "Investigate root cause"],
    }
    return mapping.get(kind, ["Investigate further"])


def analyze(rows, log_path):
    incidents = []
    now_ts = int(time.time())
    seen_ids = set()
    dup_counts = defaultdict(int)

    # CSV-based checks
    for r in rows:
        rid = (r.get("return_id") or "<missing-id>").strip()
        # required fields
        missing = [f for f in REQUIRED_FIELDS if not (r.get(f) and str(r.get(f)).strip())]
        if missing:
            incidents.append(build_incident("missing_field", f"Missing required fields for {rid}", "medium", {"id": rid, "missing": missing}))

        # numeric AGI parse
        agi = (r.get("agi") or "").strip()
        try:
            if agi == "" or agi.lower() == "nan":
                raise ValueError("empty or nan")
            _ = float(agi)
        except Exception:
            incidents.append(build_incident("parse_error", f"AGI parse error for {rid}", "medium", {"id": rid, "agi_raw": agi}))

        # missing docs
        missing_docs = []
        for d in DOC_FIELDS:
            v = (r.get(d) or "").strip()
            if v in ("0", "", "false", "False", "None"):
                missing_docs.append(d)
        if missing_docs:
            incidents.append(build_incident("missing_docs", f"Missing documents for {rid}", "medium", {"id": rid, "missing_docs": missing_docs}))

        # duplicates
        if rid in seen_ids:
            dup_counts[rid] += 1
            incidents.append(build_incident("duplicate", f"Duplicate return_id {rid}", "medium", {"id": rid}))
        else:
            seen_ids.add(rid)

        # stuck detection (only if processing and start_ts provided)
        status = (r.get("status") or "").lower()
        try:
            start = int(r.get("start_ts") or 0)
        except Exception:
            start = 0
        if status == "processing" and start > 0 and (now_ts - start) > STUCK_SECONDS:
            incidents.append(build_incident("stuck", f"Stuck processing for {rid}", "medium", {"id": rid, "start_ts": start, "elapsed_s": now_ts - start}))

        # explicit failed status
        if status == "failed":
            incidents.append(build_incident("failed_job", f"Job failed: {rid}", "medium", {"id": rid}))

    # log scanning
    log_findings = scan_log_for_errors(log_path)
    for l in log_findings:
        sev = "high" if "Disk full" in l else "medium"
        incidents.append(build_incident("log_error", f"Log error detected: {l[:140]}", sev, {"line": l}))

    # disk check
    free_pct = check_disk("/")
    if free_pct < DISK_WARNING_PCT:
        incidents.append(build_incident("disk_low", f"Low disk space: {free_pct:.1f}% free", "high", {"free_pct": free_pct}))

    # summary
    summary = {"total": len(incidents)}
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for i in incidents:
        counts[i["severity"]] = counts.get(i["severity"], 0) + 1
    summary.update(counts)
    report = {"generated_at": now_ts, "summary": summary, "incidents": incidents}
    return report


def pretty_print(report):
    t = datetime.fromtimestamp(report["generated_at"]).isoformat()
    print(f"\n=== Incident Report ({t}) ===")
    print(f"Total incidents: {report['summary']['total']}")
    print(f"critical: {report['summary'].get('critical',0)}, high: {report['summary'].get('high',0)}, medium: {report['summary'].get('medium',0)}")
    print("\nTop incidents:")
    for i in report["incidents"][:8]:
        print(f"- [{i['severity'].upper()}] {i['title']}")
        if i.get("details"):
            print(f"   details: {i['details']}")
            print(f"   remediation: {i['suggested_remediation'][:2]}")
    print("=== End ===\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=DEFAULT_CSV)
    ap.add_argument("--log", default=DEFAULT_LOG)
    ap.add_argument("--out", default=OUT_JSON)
    args = ap.parse_args()

    rows = load_csv(args.csv)
    report = analyze(rows, args.log)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    pretty_print(report)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()