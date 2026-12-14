#!/usr/bin/env python3
"""Fail-only-on-new ERC/DRC check for Lamoka1-DEV-Brain.

Compares a kicad-cli ERC or DRC JSON report against the committed baseline
(tools/ci-baseline.json) and fails only when a NEW error-severity violation
appears. Known pre-existing errors stay listed in the baseline until fixed;
fixing one lets you delete its line from the baseline (CI also reports
baseline entries that no longer occur, so the baseline can be ratcheted down).

Violation signature:  severity|type|sorted item descriptions
Positions/uuids are excluded, so moving a part does not break the baseline.

Usage:
  ci_baseline_check.py check erc erc.json
  ci_baseline_check.py check drc drc.json
  ci_baseline_check.py write          # regenerate baseline from fresh reports
Exit code 0 = no new errors, 1 = new errors (or tool/report problem).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "tools" / "ci-baseline.json"
BOARD_DIR = ROOT / "HARDWARE" / "Kicad files"
BOARD = "Lamoka1-DEV-board"


def signatures(report: dict, severity: str) -> list[str]:
    out: list[str] = []
    if "sheets" in report:  # ERC
        groups = [v for s in report["sheets"] for v in s.get("violations", [])]
    else:  # DRC
        groups = report.get("violations", [])
    for v in groups:
        if v.get("severity") != severity:
            continue
        items = sorted(i.get("description", "") for i in v.get("items", []))
        out.append(f"{v.get('severity')}|{v.get('type')}|{';;'.join(items)}")
    return sorted(out)


def unconnected_signatures(report: dict) -> list[str]:
    """Stable signatures for unconnected items, one per net.

    kicad-cli reports unconnected items as arbitrary pairs with varying
    partners, pad subsets and track lengths between runs, so any signature
    built from the item descriptions churns. The only stable fact is which
    NET is unconnected: one signature per net. A net disappears from the
    list once its routing is complete; a newly unconnected net is a new
    signature.
    """
    import re

    nets: set[str] = set()
    leftovers: list[str] = []
    for it in report.get("unconnected_items", []) or []:
        descs = sorted(i.get("description", "") for i in it.get("items", []))
        found = sorted({m for d in descs for m in re.findall(r"\[([^\]]+)\]", d)})
        if found:
            nets.update(found)
        else:
            norm = ";".join(re.sub(r", length [\d.]+ mm", "", d) for d in descs)
            leftovers.append(f"error|unconnected|?|{norm}")
    return sorted([f"error|unconnected|{n}" for n in nets] + leftovers)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check(kind: str, report_path: Path) -> int:
    baseline = load(BASELINE)
    report = load(report_path)
    wanted = signatures(report, "error")
    if kind == "drc":
        wanted = sorted(wanted + unconnected_signatures(report))
    allowed = sorted(baseline[kind]["errors"])
    new = [s for s in wanted if s not in allowed]
    fixed = [s for s in allowed if s not in wanted]
    total_warn = len(signatures(report, "warning"))
    print(f"{kind.upper()}: {len(wanted)} error(s) (baseline {len(allowed)}), "
          f"{total_warn} warning(s)")
    for s in fixed:
        print(f"  baseline-fixed (remove from baseline): {s}")
    if new:
        print(f"{kind.upper()} FAILED: {len(new)} new error(s) not in baseline:")
        for s in new:
            print(f"  NEW {s}")
        return 1
    print(f"{kind.upper()} OK: no new errors")
    return 0


def write_baseline(erc_path: Path, drc_path: Path) -> int:
    erc, drc = load(erc_path), load(drc_path)
    data = {
        "note": (
            "Known pre-existing ERC/DRC errors. CI fails only on errors not "
            "listed here. Delete a line when its violation is fixed. "
            "Regenerate with: python3 tools/ci_baseline_check.py write"
        ),
        "erc": {"errors": signatures(erc, "error")},
        "drc": {
            "errors": sorted(
                signatures(drc, "error") + unconnected_signatures(drc)
            )
        },
    }
    BASELINE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {BASELINE} "
          f"(erc {len(data['erc']['errors'])}, drc {len(data['drc']['errors'])})")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "check" and argv[2] in ("erc", "drc"):
        return check(argv[2], Path(argv[3]))
    if len(argv) == 2 and argv[1] == "write":
        return write_baseline(
            ROOT / "reports" / "erc.json", ROOT / "reports" / "drc.json"
        )
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
