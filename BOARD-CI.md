# Board CI

What runs automatically for this repository on every push and pull request, and how to run the same checks yourself.

## Where it runs

The KiCad work runs on `cactuslab-dev-brain`, the self-hosted GitHub Actions runner on this laptop (service `github-runner-dev-brain.service`, label `cactuslab`, starts at boot). It has to run locally because the board's 3D models are deliberately **not tracked in this repository** — they are kept/generated locally under `HARDWARE/Kicad files/components/3dmodels` (with `tools/make_*.py`). On a GitHub-hosted runner those model files do not exist and any render produced there would be a bare board.

The board refers to `${KIPRJMOD}/components/3dmodels`, which `.gitignore` keeps out of the repo. `actions/checkout` starts without ignored files, so the workflow replaces any checkout copy with a symlink to the local checkout on this laptop (`$HOME/Flamingo&Cactus/Lamoka1-project/Lamoka1-DEV-Brain/HARDWARE/Kicad files/components/3dmodels`, with the old NOTDISTRIBUTE path as a fallback) before rendering, then verifies every model reference resolves. The same local models are used by the pre-commit hook (`.githooks/pre-commit`, installed with `tools/install-hooks.sh`). Without the models the renderer refuses to run rather than commit a bare-board picture.

Both the local hook and CI call `tools/update_board_artifacts.py`:

- **Local commit / PR branch**: the hook runs it with `--staged --checks`. It reads the board/schematic/project files from the Git index (the exact tree being committed), regenerates the 3D renders, the date-pinned schematic PDF, and the deterministic interactive BOM, runs the ERC/DRC baseline gate on that snapshot, then stages `Images/`, `Build/Schematic_Lamoka1-DEV-board.pdf` and `HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html`. Every local commit is therefore already PR-ready.
- **Determinism**: the schematic PDF has its `/CreationDate` and `/ModDate` pinned; the iBOM is generated from a snapshot with a fixed board mtime (`2000-01-01 00:00:00 UTC`, `TZ=UTC`); the 3D render gate compares visually (`DIFF_FLOOR`/`MIN_CHANGED`) so renderer sampling noise never rewrites committed images. A PR from the same tree regenerates identical bytes and passes the stale-artifact check.

A fork pull request never touches the laptop. Fork PRs run only the hosted `fork-check` job, which fails when a board edit arrives without new renders.

## What the workflow does

`.github/workflows/board-checks.yml`, job `board`:

1. **ERC** — `kicad-cli sch erc --severity-all --output reports/erc.rpt` plus a JSON report at `reports/erc.json`. Fails only on ERC errors beyond `tools/ci-baseline.json`.
2. **DRC** — `kicad-cli pcb drc --severity-all --refill-zones --output reports/drc.rpt` plus a JSON report at `reports/drc.json`. Fails only on new DRC errors or unconnected items beyond the baseline. `--refill-zones` stops a stale zone fill from turning one real clearance into hundreds.
3. **Board artifacts** — `python3 tools/update_board_artifacts.py` regenerates `Images/` (top/bottom/iso + WebP + rotating GIFs), the date-pinned `Build/Schematic_Lamoka1-DEV-board.pdf`, and the deterministic `HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html` (InteractiveHtmlBom at the pinned commit, cached under `~/.cache/ibom`). The 3D render gate always runs and writes all views only when the top view visibly changed.
4. **Stale-artifact check** — on a pull request, any difference in those generated files fails the job with `Generated board files are stale. Run the board checks locally and commit the result.` (normally impossible because the pre-commit hook already ran the same deterministic generator).

## Push vs pull request

- **Pr for every commit (recommended flow)**: commit locally on a branch (the pre-commit hook updates/verifies all artifacts), push the branch, open a PR. The PR job regenerates the same artifacts deterministically, runs ERC/DRC and fails if anything is stale or has new violations. Approve and merge when green.
- **Push to `master` / merged PR**: the job commits any remaining regenerated files itself as `github-actions[bot]` with `[skip ci]`, so the artifacts in the repo always match the board. That commit step runs even when ERC or DRC fails, so a red check cannot leave the published renders stale.
- **Pull request from a branch in this repo**: same board job as above, but it **fails** instead of pushing if generated files differ from the PR commit.
- **Fork pull request**: hosted file check only (security: fork code must not run on the laptop).

## Baseline gate

CI gates on `tools/ci-baseline.json`: known ERC errors and known DRC errors/unconnected items listed there are tolerated, and only NEW errors fail the job, in CI and in `tools/ci_gate.py`. The board has known ERC errors, so the baseline keeps the job meaningful while they are fixed. Delete a baseline line as its violation is fixed. The full reports are always uploaded, so every item stays visible.

## Run the checks yourself

From the repository root:

```sh
mkdir -p reports
kicad-cli sch erc --format json --severity-all --output reports/erc.json "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_sch"
kicad-cli sch erc --severity-all --output reports/erc.rpt "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_sch" || true
python3 tools/ci_baseline_check.py check erc reports/erc.json
kicad-cli pcb drc --format json --severity-all --refill-zones --output reports/drc.json "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_pcb"
kicad-cli pcb drc --severity-all --refill-zones --output reports/drc.rpt "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_pcb" || true
python3 tools/ci_baseline_check.py check drc reports/drc.json
python3 tools/update_board_artifacts.py --staged --checks   # exactly what pre-commit runs
python3 tools/update_board_artifacts.py --checks             # working tree instead of index
python3 tools/ci_gate.py              # the same checks CI uses, as a gate
```

Interactive BOM:

```sh
git init -q /tmp/ibom
git -C /tmp/ibom fetch -q --depth 1 https://github.com/openscopeproject/InteractiveHtmlBom.git 363d5df487cb7d9ed34d2e4b3288683835f00dce
git -C /tmp/ibom checkout -q FETCH_HEAD
INTERACTIVE_HTML_BOM_NO_DISPLAY=1 python3 /tmp/ibom/InteractiveHtmlBom/generate_interactive_bom.py \
  --no-browser --dest-dir BOM --name-format Lamoka1-DEV-Brain "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_pcb"
```

The ERC and DRC reports land in `reports/`, which is git-ignored, and CI uploads them as a `board-reports` artifact.

## If the laptop is rebuilt

Settings → Actions → Runners → New self-hosted runner on this repository gives you the token and download. Configure it unattended with `--labels cactuslab`, then start it as a systemd user service pointing at `bin/runsvc.sh`. Keep the label `cactuslab`; the workflow selects runners by label.
