#!/usr/bin/env python3
"""Regenerate every committed board artifact deterministically.

Used by both the local pre-commit hook (``--staged``) and the GitHub
Actions board job, so a PR generated locally matches what CI regenerates
exactly:

  * Images/lamoka1-dev-brain-render-*.{png,webp,gif}  (tools/render_3d.py)
  * Build/Schematic_Lamoka1-DEV-board.pdf             (KiCad export, dates pinned)
  * HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html   (InteractiveHtmlBom, mtime pinned)

In ``--staged`` mode the board/schematic/project files are read from the
Git index (the exact tree being committed), so unstaged local edits do not
leak into the generated artifacts. Models remain local-only and are
resolved through ${KIPRJMOD}/components/3dmodels via a snapshot directory
that symlinks the local components folder.

``--checks`` also runs ERC and DRC on the snapshot and applies
tools/ci-baseline.json (same gate as CI), so the pre-commit hook catches
board violations before they reach a PR.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD_DIR = ROOT / "HARDWARE" / "Kicad files"
BOARD_NAME = "Lamoka1-DEV-board"
BOARD_PCB = BOARD_DIR / f"{BOARD_NAME}.kicad_pcb"
BOARD_SCH = BOARD_DIR / f"{BOARD_NAME}.kicad_sch"
BOARD_PRO = BOARD_DIR / f"{BOARD_NAME}.kicad_pro"
FP_TABLE = BOARD_DIR / "fp-lib-table"
SYM_TABLE = BOARD_DIR / "sym-lib-table"

PDF_OUT = ROOT / "Build" / f"Schematic_{BOARD_NAME}.pdf"
IBOM_OUT = BOARD_DIR / "BOM" / "Lamoka1-DEV-Brain.html"
IBOM_NAME = "Lamoka1-DEV-Brain"
IBOM_PIN = "363d5df487cb7d9ed34d2e4b3288683835f00dce"
IBOM_URL = "https://github.com/openscopeproject/InteractiveHtmlBom.git"

PDF_FIXED_DATE = b"D:20000101000000"
FIXED_MTIME = 946684800  # 2000-01-01 00:00:00 UTC, deterministic iBOM date


def run(cmd: list[str], *, env: dict[str, str] | None = None, cwd: Path | None = None) -> None:
    e = {k: v for k, v in os.environ.items() if k not in ("APPDIR", "APPIMAGE")}
    if env:
        e.update(env)
    proc = subprocess.run(cmd, cwd=cwd or ROOT, env=e)
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)


def snapshot_bytes(path: Path, staged: bool) -> bytes | None:
    if staged:
        rel = path.relative_to(ROOT).as_posix()
        proc = subprocess.run(
            ["git", "show", f":{rel}"],
            cwd=ROOT, capture_output=True,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout
    return path.read_bytes() if path.exists() else None


def make_snapshot(tmp: Path, staged: bool) -> Path:
    """Write board files into tmp under their real names and link components."""
    snap = tmp / "project"
    snap.mkdir(parents=True, exist_ok=True)
    mapping = [
        (BOARD_PCB, f"{BOARD_NAME}.kicad_pcb"),
        (BOARD_SCH, f"{BOARD_NAME}.kicad_sch"),
        (BOARD_PRO, f"{BOARD_NAME}.kicad_pro"),
        (FP_TABLE, "fp-lib-table"),
        (SYM_TABLE, "sym-lib-table"),
    ]
    for src, name in mapping:
        data = snapshot_bytes(src, staged)
        if data is None and src in (BOARD_PCB, BOARD_SCH):
            raise SystemExit(f"update_board_artifacts: missing {src}")
        if data is not None:
            (snap / name).write_bytes(data)

    for name in ("components", "libraries"):
        target = BOARD_DIR / name
        link = snap / name
        if target.exists() and not link.exists():
            link.symlink_to(target)
    return snap


def write_if_changed(path: Path, data: bytes) -> bool:
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def generate_renders(snap: Path) -> None:
    env = {"LAMOKA_BOARD_PCB": str(snap / f"{BOARD_NAME}.kicad_pcb")}
    run([sys.executable, str(ROOT / "tools" / "render_3d.py")], env=env)


def generate_pdf(snap: Path, tmp: Path) -> bool:
    out_dir = tmp / "pdf"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"Schematic_{BOARD_NAME}.pdf"
    run([
        "kicad-cli", "sch", "export", "pdf",
        "--output", str(out), str(snap / f"{BOARD_NAME}.kicad_sch"),
    ])
    data = out.read_bytes()
    data = re.sub(rb"/CreationDate \(D:[0-9:]+\)", b"/CreationDate (" + PDF_FIXED_DATE + b")", data)
    data = re.sub(rb"/ModDate \(D:[0-9:]+\)", b"/ModDate (" + PDF_FIXED_DATE + b")", data)
    return write_if_changed(PDF_OUT, data)


def find_ibom_plugin() -> Path:
    candidates = [
        Path.home() / ".cache" / "ibom" / "InteractiveHtmlBom" / IBOM_PIN,
    ]
    candidates += [
        Path(p) for p in sorted(glob.glob(str(Path.home() / ".cache" / "ibom" / "*" / "*" / IBOM_PIN)))
    ]
    for cand in candidates:
        script = cand / "InteractiveHtmlBom" / "generate_interactive_bom.py"
        if not script.is_file():
            continue
        rev = subprocess.run(
            ["git", "-C", str(cand), "rev-parse", "HEAD"],
            capture_output=True, text=True,
        )
        if rev.returncode == 0 and rev.stdout.strip() == IBOM_PIN:
            return script

    plugin = candidates[0]
    plugin.parent.mkdir(parents=True, exist_ok=True)
    if plugin.exists():
        shutil.rmtree(plugin)
    tmp = Path(tempfile.mkdtemp(prefix=".ibom-", dir=str(plugin.parent)))
    try:
        run(["git", "init", "-q", str(tmp)])
        run(["git", "-C", str(tmp), "fetch", "-q", "--depth", "1", IBOM_URL, IBOM_PIN])
        run(["git", "-C", str(tmp), "checkout", "-q", "FETCH_HEAD"])
        tmp.rename(plugin)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
    script = plugin / "InteractiveHtmlBom" / "generate_interactive_bom.py"
    if not script.is_file():
        raise SystemExit("update_board_artifacts: failed to obtain InteractiveHtmlBom")
    return script


def generate_ibom(snap: Path, tmp: Path) -> bool:
    board = snap / f"{BOARD_NAME}.kicad_pcb"
    os.utime(board, (FIXED_MTIME, FIXED_MTIME))
    plugin = find_ibom_plugin()
    out_dir = tmp / "ibom"
    out_dir.mkdir(parents=True, exist_ok=True)
    env = {
        "TZ": "UTC",
        "INTERACTIVE_HTML_BOM_NO_DISPLAY": "1",
    }
    run([
        sys.executable, str(plugin),
        "--no-browser", "--dest-dir", str(out_dir),
        "--name-format", IBOM_NAME, str(board),
    ], env=env)
    out = out_dir / f"{IBOM_NAME}.html"
    if not out.is_file():
        raise SystemExit(f"update_board_artifacts: iBOM was not created at {out}")
    return write_if_changed(IBOM_OUT, out.read_bytes())


def run_checks(snap: Path, tmp: Path) -> None:
    reports = tmp / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    erc = reports / "erc.json"
    drc = reports / "drc.json"
    run([
        "kicad-cli", "sch", "erc", "--format", "json", "--severity-all",
        "--output", str(erc), str(snap / f"{BOARD_NAME}.kicad_sch"),
    ])
    run([sys.executable, str(ROOT / "tools" / "ci_baseline_check.py"), "check", "erc", str(erc)])
    run([
        "kicad-cli", "pcb", "drc", "--format", "json", "--severity-all",
        "--refill-zones", "--output", str(drc), str(snap / f"{BOARD_NAME}.kicad_pcb"),
    ])
    run([sys.executable, str(ROOT / "tools" / "ci_baseline_check.py"), "check", "drc", str(drc)])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--staged", action="store_true", help="use the git index tree instead of the working tree")
    ap.add_argument("--checks", action="store_true", help="also run ERC/DRC baseline gate on the snapshot")
    ap.add_argument("--no-renders", action="store_true")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--no-ibom", action="store_true")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="lamoka-artifacts-") as td:
        tmp = Path(td)
        snap = make_snapshot(tmp, args.staged)
        if not args.no_pdf:
            changed = generate_pdf(snap, tmp)
            print(f"update_board_artifacts: PDF {'updated' if changed else 'current'}", flush=True)
        if not args.no_renders:
            generate_renders(snap)
        if not args.no_ibom:
            changed = generate_ibom(snap, tmp)
            print(f"update_board_artifacts: iBOM {'updated' if changed else 'current'}", flush=True)
        if args.checks:
            run_checks(snap, tmp)
            print("update_board_artifacts: ERC/DRC baseline gate passed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
