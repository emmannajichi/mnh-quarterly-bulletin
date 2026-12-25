"""This module does one run, start to finish: read, check, prepare, compute, write.

The run stops on a missing file or a renamed column (sources.py, parse.py),
because both would make a wrong bulletin look right. Everything else, hard
check failures included, is reported and handled by prepare.py's rules, so
one bad row doesn't stop a quarter's bulletin.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from . import checks, labels, prepare
from . import metrics as m
from .checks import Finding
from .parse import Data, build
from .sources import matches_sample, read_all

# The Referral tier has two facilities in the sample, which is too few for a funnel plot.
FUNNEL_LEVELS = ["Health Center", "District", "Provincial"]


@dataclass
class Run:
    raw_dir: Path
    hashes: dict[str, str]
    data: Data
    findings: list[Finding]
    treated: pd.DataFrame
    quarter: str
    previous: str
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    facts: dict[str, Any] = field(default_factory=dict)
    started: str = ""


def run(raw_dir: Path, months: str = labels.AS_FILED) -> Run:
    """Compute everything a bulletin needs from the five files in raw_dir.

    months says how to read the month labels: as filed, or in the order the rows
    were filed when the labels have slipped (labels.py says how I can tell)."""
    started = datetime.now(UTC).isoformat(timespec="seconds")
    raw, hashes = read_all(raw_dir)
    data = build(raw)
    month_readings = labels.readings(data.typed["clinical_neonatal"])
    if months == labels.IN_ORDER:
        data.typed["clinical_neonatal"] = labels.in_order(data.typed["clinical_neonatal"])
    findings = checks.run_all(data, hashes, raw_dir)
    treated = prepare.treatment(findings)
    usable = prepare.usable_clinical(data, treated)
    quarter, previous = m.latest_complete_quarter(usable)
    named = m.facility_labels(data)

    funnel_deaths = m.facility_funnel(usable, named, quarter)
    funnel_still = m.facility_funnel(usable, named, quarter, "stillbirths", "total_deliveries")
    tables = {
        "deliveries": m.deliveries(usable, quarter, previous),
        "top_ten": m.top_ten(usable, named, quarter, previous),
        "newborn_rates": m.newborn_rates(usable, quarter),
        "newborn_rates_previous": m.newborn_rates(usable, previous),
        "causes": m.causes(usable, quarter),
        "at_risk": m.at_risk(usable, quarter),
        "monthly_deaths": m.monthly_rates(usable),
        "monthly_stillbirths": m.monthly_rates(usable, "stillbirths", "total_deliveries"),
        "funnel_deaths": funnel_deaths,
        "funnel_stillbirths": funnel_still,
        "facility_change": m.facility_change(usable, named, quarter=quarter, previous=previous),
        "query_list": prepare.query_list(treated),
        "withheld_months": prepare.withheld_months(data),
        "month_readings": month_readings,
        "name_repairs": prepare.name_repairs(data, treated),
        "facility_months": m.facility_months(usable, named),
    }
    facts = {
        "quarter": quarter,
        "previous": previous,
        "facilities": int(data.typed["facilities"]["facility_id"].nunique()),
        "month labels read": months,
        "usable months": sorted(str(p) for p in usable["reporting_month"].unique()),
        "deaths change": m.rate_change(usable, "newborn_deaths", "live_births", quarter, previous),
        "stillbirths change": m.rate_change(usable, "stillbirths", "total_deliveries", quarter, previous),
        "completeness": m.completeness(data),
        "deaths dispersion": m.dispersion(funnel_deaths, FUNNEL_LEVELS),
        "stillbirths dispersion": m.dispersion(funnel_still, FUNNEL_LEVELS),
        "held back rows": int(
            (
                (treated["treatment"] == prepare.HOLD)
                & (treated["table"] == "clinical_neonatal")
                & treated["line"].notna()
            ).sum()
        ),
        "names repaired": len(tables["name_repairs"]),
    }
    return Run(raw_dir, hashes, data, findings, treated, quarter, previous, tables, facts, started)


def findings_table(findings: list[Finding]) -> pd.DataFrame:
    """List the checks, one row each, with what each tested and what it found."""
    return pd.DataFrame(
        [
            {
                "check": f.id,
                "title": f.title,
                "rule": f.rule,
                "severity": f.severity,
                "table": f.table,
                "checked": f.checked,
                "failed": f.failed,
                "result": f.result,
            }
            for f in findings
        ]
    )


def manifest(r: Run) -> dict[str, Any]:
    """Record what a reader needs to trust or reproduce this run."""
    same = matches_sample(r.hashes)
    return {
        "started": r.started,
        "inputs": {t: {"sha256": h, "same as the sample of 16 Dec 2026": same[t]} for t, h in r.hashes.items()},
        "checks": {
            "run": len(r.findings),
            "failed": sum(not f.passed for f in r.findings),
            "hard failed": sum(not f.passed and f.severity == "hard" for f in r.findings),
        },
        "facts": r.facts,
    }


def write_outputs(r: Run, out_dir: Path) -> list[Path]:
    """Write every table as CSV, plus the run's manifest, into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "tables").mkdir(exist_ok=True)
    written = []
    for name, frame in {"checks": findings_table(r.findings), "annex": r.treated, **r.tables}.items():
        path = out_dir / "tables" / f"{name}.csv"
        frame.to_csv(path, index=False)
        written.append(path)
    path = out_dir / "run.json"
    path.write_text(json.dumps(manifest(r), indent=2, default=str), encoding="utf-8")
    written.append(path)
    return written


def database_tables(r: Run) -> dict[str, dict[str, pd.DataFrame]]:
    """Sort the run's tables into layers, ready for load.write."""
    facts = pd.DataFrame([{"name": k, "value": json.dumps(v, default=str)} for k, v in r.facts.items()])
    # This records whether each file is the sample shared on 16 Dec 2026, as run.json does, so the
    # dashboard can label sample figures the way the bulletin does.
    same = matches_sample(r.hashes)
    inputs = pd.DataFrame([{"table": t, "sha256": h, "same as the sample": same[t]} for t, h in r.hashes.items()])
    return {
        "raw": {**r.data.raw, "inputs": inputs},
        "checked": {
            **r.data.typed,
            "checks": findings_table(r.findings),
            "annex": r.treated,
            "problems": r.data.problems,
        },
        "bulletin": {**r.tables, "facts": facts},
    }
