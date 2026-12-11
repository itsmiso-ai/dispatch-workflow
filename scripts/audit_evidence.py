"""Validate the evidence required to advance the audit success cursor."""

import json
import re
import shutil
import subprocess

SURFACES = {"code", "issues", "pulls", "dependencies", "coverage", "deployment"}


def verify_evidence(path, repo, lease):
    evidence = json.loads(path.read_text())
    if not isinstance(evidence, dict):
        raise ValueError("evidence must be an object")
    sha = evidence.get("sha")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("evidence needs the full audited commit SHA")
    if not lease or evidence.get("lease") != lease or evidence.get("repo") != repo:
        raise ValueError("evidence must match this repository and lease")
    surfaces = evidence.get("surfaces")
    if not isinstance(surfaces, dict) or any(not text(surfaces.get(k)) for k in SURFACES):
        raise ValueError("each audit surface needs a specific evidence note")
    checks = evidence.get("checks")
    if not isinstance(checks, dict) or not checks:
        raise ValueError("list repo-required checks and their evidence")
    for name, check in checks.items():
        if not isinstance(check, dict) or not text(check.get("reference")):
            raise ValueError(f"{name}: missing evidence reference")
        if check.get("outcome") not in ("passed", "failed"):
            raise ValueError(f"{name}: required check did not run to a result")
        if check["outcome"] == "failed" and not text(check.get("finding")):
            raise ValueError(f"{name}: failure needs a confirmed finding or existing issue reference")
        if check.get("source") == "ci":
            run_id, job = check.get("run_id"), check.get("job")
            if type(run_id) is not int or run_id <= 0 or not text(job):
                raise ValueError(f"{name}: CI evidence needs a run ID and exact job name")
            result = subprocess.run(
                [shutil.which("gh") or "gh", "api", "--paginate", "--slurp",
                 f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                raise ValueError(f"{name}: could not read CI run {run_id}")
            conclusion = {"passed": "success", "failed": "failure"}[check["outcome"]]
            if not any(j.get("name") == job and j.get("head_sha") == sha
                       and j.get("status") == "completed" and j.get("conclusion") == conclusion
                       for page in json.loads(result.stdout) for j in page.get("jobs", [])):
                raise ValueError(f"{name}: exact-commit CI job evidence did not match")
        elif check.get("source") != "local":
            raise ValueError(f"{name}: source must be local or ci")
    if not text(evidence.get("filing")):
        raise ValueError("record verified filing, deduplication, or no actionable findings")
    return evidence


def text(value):
    return isinstance(value, str) and bool(value.strip())
