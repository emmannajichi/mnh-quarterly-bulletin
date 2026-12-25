"""This module does one run, start to finish: read, check, prepare, compute, write.

The run stops, and says why, when a file is missing or can't be read, when a column has another name
or another format, or when the months can't make a bulletin. Everything else, hard check failures
included, is reported and handled by prepare.py's rules. So one row that breaks a rule doesn't stop a
quarter's bulletin. One late or doubled report can, because it takes its month away from everybody
(prepare.clean_months says why, and why that has to change).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pandas as pd

from . import checks, labels, prepare
from . import metrics as m
from . import reference as ref
from .checks import Finding
from .parse import Data, build
from .sources import matches_sample, origin, read_all

# This is the folder for what the checks found when a run stops.
STOPPED = "stopped"
STOPPED_TABLES = ("checks", "annex", "query_list", "withheld_months")


@dataclass
class Run:
    """This is everything one run computed: the files it read, what the checks found, the bulletin's tables, and the
    facts its sentences are built from."""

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


class NoBulletinError(ValueError):
    """The files were read and checked, but they can't make a bulletin. It carries the checks, so that the
    person who has to put the files right can still see them."""

    def __init__(self, why: str, findings: list[Finding], treated: pd.DataFrame, withheld: pd.DataFrame) -> None:
        super().__init__(why)
        self.findings, self.treated, self.withheld = findings, treated, withheld


def stop_on_duplicates(data: Data) -> None:
    """Stop when facilities.csv lists a facility twice, because every figure needs one level and one
    district for each facility, and nothing in the file says which line is right."""
    f = data.typed["facilities"]
    twice = f[f["facility_id"].duplicated(keep=False)]
    if len(twice):
        fid = twice["facility_id"].iloc[0]
        lines = " and ".join(str(i) for i in twice.index[twice["facility_id"] == fid])
        raise ValueError(f"facilities.csv lists {fid} more than once (lines {lines}). Keep the right one.")


def run(raw_dir: Path, months: str = labels.AS_FILED) -> Run:
    """Compute everything a bulletin needs from the five files in raw_dir.

    months says how to read the month labels: as filed, or in the order the rows
    were filed when the labels have slipped (labels.py says how I can tell).

    Once the files can be read, the checks run on all of them before anything is computed. So when the
    files can't make a bulletin, there is still a list of what to put right (NoBulletinError)."""
    started = datetime.now(UTC).isoformat(timespec="seconds")
    raw, hashes = read_all(raw_dir)
    data = build(raw)
    clinical = data.typed["clinical_neonatal"]
    month_readings, slipped = labels.readings(clinical), labels.slipped(clinical)
    if months == labels.IN_ORDER:
        data.typed["clinical_neonatal"] = labels.in_order(clinical)
    findings = checks.run_all(data, hashes, raw_dir)
    treated = prepare.treatment(findings)
    withheld = prepare.withheld_months(data)
    try:
        quarter, previous, tables, facts = compute(data, treated)
    except ValueError as err:
        gaps = "; ".join(f"{r['month']}: {r['why']}" for r in withheld.tail(3).to_dict("records"))
        why = f"{err} The last months left out: {gaps}." if gaps else str(err)
        raise NoBulletinError(why, findings, treated, withheld) from err
    tables |= {"withheld_months": withheld, "month_readings": month_readings}
    facts |= {"files read": origin(hashes), "month labels read": months, "month labels look slipped": slipped}
    return Run(raw_dir, hashes, data, findings, treated, quarter, previous, tables, facts, started)


def compute(data: Data, treated: pd.DataFrame) -> tuple[str, str, dict[str, pd.DataFrame], dict[str, Any]]:
    """Compute the quarter, the bulletin's tables and the facts its sentences use, from the checked data."""
    stop_on_duplicates(data)
    usable = prepare.usable_clinical(data, treated)
    quarter, previous = m.latest_complete_quarter(usable)
    listed = set(data.typed["facilities"]["facility_id"])
    usable, left_out = prepare.like_for_like(usable, listed, quarter, previous)
    named = m.facility_labels(data)

    deliveries_change = m.deliveries_change(usable, quarter, previous)
    top_ten = m.top_ten(usable, named, quarter, previous, deliveries_change["spread"])
    funnel_deaths = m.facility_funnel(usable, named, quarter)
    funnel_still = m.facility_funnel(usable, named, quarter, "stillbirths", "total_deliveries")
    tables = {
        "deliveries": m.deliveries(usable, quarter, previous),
        "top_ten": top_ten,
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
        "held_in_clean_months": prepare.held_in_clean_months(data, treated),
        "name_repairs": prepare.name_repairs(data, treated),
        "facility_months": m.facility_months(usable, named),
    }
    facts = {
        "quarter": quarter,
        "previous": previous,
        "facilities": len(listed),
        "facilities left out of both quarters": left_out,
        "facilities with no known level": sorted(named.index[named["tier"] == ref.UNKNOWN_LEVEL]),
        "usable months": sorted(str(p) for p in usable["reporting_month"].unique()),
        "deliveries change": deliveries_change,
        "just below the top ten": m.just_below(usable, named, quarter, deliveries_change["spread"], top_ten),
        "deaths change": m.rate_change(usable, "newborn_deaths", "live_births", quarter, previous),
        "stillbirths change": m.rate_change(usable, "stillbirths", "total_deliveries", quarter, previous),
        "completeness": m.completeness(data),
        "deaths dispersion": m.dispersion(funnel_deaths, m.funnel_levels(funnel_deaths)),
        "stillbirths dispersion": m.dispersion(funnel_still, m.funnel_levels(funnel_still)),
        "held back rows": len(prepare.held_lines(treated)),
        "names repaired": len(tables["name_repairs"]),
    }
    return quarter, previous, tables, facts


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


def code_version() -> str:
    """Return the package's version with a fingerprint of its code. Two runs with the same fingerprint used the
    same code, which the version alone can't show, because it only moves when somebody remembers to move it."""
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return f"{version('mnh-quarterly-bulletin')}+{digest.hexdigest()[:12]}"


def manifest(r: Run) -> dict[str, Any]:
    """Record what a reader needs to trust or repeat this run: the files by their hashes, the code by its
    fingerprint, what the checks found, and the facts on the page."""
    same = matches_sample(r.hashes)
    return {
        "code version": code_version(),
        "started": r.started,
        "inputs": {t: {"sha256": h, "same as the sample of 16 Dec 2026": same[t]} for t, h in r.hashes.items()},
        "checks": {
            "run": len(r.findings),
            "failed": sum(not f.passed for f in r.findings),
            "hard failed": sum(not f.passed and f.severity == "hard" for f in r.findings),
        },
        "facts": r.facts,
    }


def write_tables(tables: dict[str, pd.DataFrame], folder: Path) -> list[Path]:
    """Write each table as a CSV into a folder."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, frame in tables.items():
        path = folder / f"{name}.csv"
        frame.to_csv(path, index=False)
        written.append(path)
    return written


def write_checks(stopped: NoBulletinError, out_dir: Path) -> list[Path]:
    """Write what the checks found when there is no bulletin, so somebody can put the files right. It goes to a
    folder of its own, so the last issue's page and tables stay together and stay true to each other."""
    query_list = prepare.query_list(stopped.treated)
    tables = (findings_table(stopped.findings), stopped.treated, query_list, stopped.withheld)
    return write_tables(dict(zip(STOPPED_TABLES, tables, strict=True)), out_dir / STOPPED)


def write_outputs(r: Run, out_dir: Path) -> list[Path]:
    """Write every table as CSV, plus the run's manifest, into out_dir. Assumption: only the latest issue
    is kept here, because each run replaces the files of the last. To keep an issue, copy the folder."""
    written = write_tables({"checks": findings_table(r.findings), "annex": r.treated, **r.tables}, out_dir / "tables")
    if (out_dir / STOPPED).exists():
        # An earlier run stopped here. Its lists are about files that have since been put right, so I clear them, and
        # only them.
        for name in STOPPED_TABLES:
            (out_dir / STOPPED / f"{name}.csv").unlink(missing_ok=True)
        if not any((out_dir / STOPPED).iterdir()):
            (out_dir / STOPPED).rmdir()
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
