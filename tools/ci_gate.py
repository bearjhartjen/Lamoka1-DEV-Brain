#!/usr/bin/env python3
"""Gate for the board CI workflow (Lamoka1-DEV-Brain).

Checks that the workflow has the jobs and steps the board needs, then runs
the same ERC and DRC the CI job runs. Baseline gate: known pre-existing
errors in tools/ci-baseline.json are tolerated, only NEW ERC/DRC errors or
unconnected items fail. Reports go to a temp folder; only reports/gate.xml
(ignored) is written.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "board-checks.yml"
REPORT = ROOT / "reports" / "gate.xml"
BOARD_DIR = ROOT / "HARDWARE" / "Kicad files"
BOARD = "Lamoka1-DEV-board"

CASES: list[tuple[str, bool, str, float]] = []


def case(name: str, passed: bool, detail: str = "", seconds: float = 0.0) -> None:
    CASES.append((name, passed, detail, seconds))


def run(cmd: list[str]) -> tuple[int, str, float]:
    started = time.monotonic()
    try:
        # Strip AppImage vars from a parent like SourceGit: KiCad would
        # otherwise look for its kiface libraries under that mount.
        env = {k: v for k, v in os.environ.items() if k not in ("APPDIR", "APPIMAGE")}
        done = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True, errors="replace", env=env
        )
        output = (done.stdout or "") + (done.stderr or "")
        return done.returncode, output, time.monotonic() - started
    except OSError as error:
        return 127, f"cannot start {cmd[0]}: {error}", time.monotonic() - started


def check_workflow() -> None:
    try:
        import yaml
    except ImportError:
        case("the workflow check has PyYAML", False, "python3 -m pip install pyyaml")
        return

    try:
        doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        case("the workflow parses as YAML", True)
    except Exception as error:  # noqa: BLE001 - the message is the result
        case("the workflow parses as YAML", False, str(error))
        return

    if not isinstance(doc, dict):
        case("the workflow is a mapping", False, repr(type(doc)))
        return

    jobs = doc.get("jobs") or {}
    board = jobs.get("board") or {}
    runs_on = board.get("runs-on") or []
    if isinstance(runs_on, str):
        runs_on = [runs_on]
    case(
        "the board job runs on the cactuslab self-hosted runner",
        "self-hosted" in runs_on and "cactuslab" in runs_on,
        repr(runs_on),
    )

    guard = str(board.get("if") or "")
    case(
        "fork pull requests stay off the self-hosted runner",
        "pull_request.head.repo.full_name == github.repository" in guard,
        guard,
    )

    steps = "\n".join(str(step.get("run") or "") for step in board.get("steps") or [])
    hook_path = ROOT / ".githooks" / "pre-commit"
    hook_text = hook_path.read_text(encoding="utf-8") if hook_path.exists() else ""
    updater_path = ROOT / "tools" / "update_board_artifacts.py"
    updater_text = updater_path.read_text(encoding="utf-8") if updater_path.exists() else ""

    for command, name in (
        ("kicad-cli sch erc", "ERC"),
        ("kicad-cli pcb drc", "DRC"),
        ("tools/update_board_artifacts.py", "the board artifact generator"),
        ("git push origin", "the artifact commit on a push"),
    ):
        case(f"the workflow runs {name}", command in steps, command)

    case(
        "a stale pull request fails instead of pushing",
        "Generated board files are stale" in steps,
    )
    workflow_text = WORKFLOW.read_text(encoding="utf-8")
    case(
        "the workflow links the local-only 3D models before rendering",
        "Link local 3D models" in workflow_text
        and "components/3dmodels" in steps
        and "Flamingo&Cactus/Lamoka1-project" in steps
        and "ln -s" in steps,
    )
    case(
        "ERC and DRC gate on the baseline (fail only on new errors)",
        "ci_baseline_check.py check erc" in steps
        and "ci_baseline_check.py check drc" in steps,
    )
    case(
        "a failed check still runs the renders",
        "success() || failure()" in str(board.get("steps") or []),
    )
    case(
        "fork pull requests still get the hosted render check",
        "fork-check" in jobs,
    )

    # The board-relevance gate: docs-only pushes skip the KiCad pipeline, but
    # only when the base is provably usable, nothing board-relevant changed,
    # and the committed artifacts exist. Everything else runs everything.
    gate = next((s for s in board.get("steps") or [] if s.get("id") == "board_changes"), {})
    gate_run = str(gate.get("run") or "")
    case(
        "the relevance gate fails open on an unusable base",
        "cat-file -e" in gate_run and "${base//0/}" in gate_run and "relevant=true" in gate_run,
        gate_run[:60],
    )
    case(
        "the relevance gate fails open when the diff cannot run",
        "if ! changed=$(git diff --name-only" in gate_run,
    )
    case(
        "the relevance gate diffs the board sources, tools and workflow",
        "HARDWARE" in gate_run and "tools" in gate_run
        and ".github/workflows/board-checks.yml" in gate_run,
    )
    case(
        "the skip requires the committed artifacts to exist",
        "Build/Schematic_$BOARD.pdf" in gate_run
        and "$TOP_RENDER" in gate_run
        and "$IBOM_NAME.html" in gate_run,
    )
    for needle, name in (
        ("kicad-cli sch erc", "ERC"),
        ("kicad-cli pcb drc", "DRC"),
        ("tools/update_board_artifacts.py", "the artifact generator"),
    ):
        step = next((s for s in board.get("steps") or [] if needle in str(s.get("run") or "")), {})
        case(
            f"{name} is skipped only when nothing board-relevant changed",
            "steps.board_changes.outputs.relevant != 'false'" in str(step.get("if") or ""),
            str(step.get("if") or ""),
        )
    case(
        "the artifact generator produces Images, PDF and iBOM deterministically",
        updater_path.exists()
        and "render_3d.py" in updater_text
        and '"export", "pdf"' in updater_text
        and "generate_interactive_bom.py" in updater_text
        and "PDF_FIXED_DATE" in updater_text
        and "FIXED_MTIME" in updater_text
        and "LAMOKA_BOARD_PCB" in updater_text,
    )
    case(
        "the local pre-commit hook checks the staged tree and stages all artifacts",
        "--staged --checks" in hook_text
        and 'git add -A -- Images Build "HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html"' in hook_text,
    )
    commit = next(
        (s for s in board.get("steps") or [] if "git add -- Images" in str(s.get("run") or "")), {}
    )
    case(
        "the artifact commit step never skips",
        "board_changes" not in str(commit.get("if") or ""),
    )
    case(
        "the iBOM clone is cached and verified against the pin",
        "IBOM_PIN" in updater_text and ".cache" in updater_text and "rev-parse" in updater_text,
    )


def check_reports() -> None:
    with tempfile.TemporaryDirectory(prefix="board-gate-") as tmp:
        tmp_path = Path(tmp)

        # Baseline gate: known pre-existing errors live in
        # tools/ci-baseline.json; only NEW errors fail. See
        # tools/ci_baseline_check.py.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ci_baseline_check as cbc  # noqa: E402

        baseline = cbc.load(cbc.BASELINE)

        erc = tmp_path / "erc.json"
        code, output, seconds = run(
            [
                "kicad-cli",
                "sch",
                "erc",
                "--format",
                "json",
                "--severity-all",
                "--output",
                str(erc),
                str(BOARD_DIR / f"{BOARD}.kicad_sch"),
            ]
        )
        case("ERC runs", code == 0 and erc.is_file(), output.strip()[-300:], seconds)
        if erc.is_file():
            current = cbc.signatures(cbc.load(erc), "error")
            new = [s for s in current if s not in baseline["erc"]["errors"]]
            case(
                "ERC has no new errors",
                not new,
                f"{len(current)} error(s), {len(new)} new: {new[:1]}",
            )

        drc = tmp_path / "drc.json"
        code, output, seconds = run(
            [
                "kicad-cli",
                "pcb",
                "drc",
                "--format",
                "json",
                "--severity-all",
                "--refill-zones",
                "--output",
                str(drc),
                str(BOARD_DIR / f"{BOARD}.kicad_pcb"),
            ]
        )
        case("DRC runs", code == 0 and drc.is_file(), output.strip()[-300:], seconds)
        if drc.is_file():
            report = cbc.load(drc)
            current = sorted(
                cbc.signatures(report, "error") + cbc.unconnected_signatures(report)
            )
            new = [s for s in current if s not in baseline["drc"]["errors"]]
            case(
                "DRC has no new errors",
                not new,
                f"{len(current)} error(s), {len(new)} new: {new[:1]}",
            )
            case(
                "DRC has no new unconnected items",
                not any(s.startswith("error|unconnected|") for s in new),
                f"{len(cbc.unconnected_signatures(report))} unconnected item(s)",
            )


def write_report() -> int:
    failures = sum(1 for _, passed, _, _ in CASES if not passed)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuite name="board-ci" tests="{len(CASES)}" failures="{failures}">',
    ]
    for name, passed, detail, seconds in CASES:
        lines.append(f'  <testcase name="{escape(name)}" time="{seconds:.3f}">')
        if not passed:
            lines.append(
                '    <failure message="'
                + escape(detail, {'"': "&quot;"})
                + '"/>'
            )
        lines.append("  </testcase>")
    lines.append("</testsuite>")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for name, passed, detail, _ in CASES:
        print(("PASS  " if passed else "FAIL  ") + name + (f"  [{detail}]" if detail and not passed else ""))
    print(f"{len(CASES) - failures} passed, {failures} failed -> {REPORT.relative_to(ROOT)}")
    return 0 if failures == 0 else 1


def main() -> int:
    check_workflow()
    check_reports()
    return write_report()


if __name__ == "__main__":
    sys.exit(main())
