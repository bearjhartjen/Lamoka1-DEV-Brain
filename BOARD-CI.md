# Board CI

What runs automatically for this repository on every push and pull request, and how to run the same checks yourself.

## Where it runs

The KiCad work runs on `cactuslab-dev-brain`, the self-hosted GitHub Actions runner on this laptop (service `github-runner-dev-brain.service`, label `cactuslab`, starts at boot). It has to run locally because the board's 3D models are deliberately **not tracked in this repository** — they are kept/generated locally under `HARDWARE/Kicad files/components/3dmodels` (with `tools/make_*.py`). On a GitHub-hosted runner those model files do not exist and any render produced there would be a bare board.

The board refers to `${KIPRJMOD}/components/3dmodels`, which `.gitignore` keeps out of the repo. `actions/checkout` starts without ignored files, so the workflow replaces any checkout copy with a symlink to the local checkout on this laptop (`$HOME/Flamingo&Cactus/Lamoka1-project/Lamoka1-DEV-Brain/HARDWARE/Kicad files/components/3dmodels`, with the old NOTDISTRIBUTE path as a fallback) before rendering, then verifies every model reference resolves. The same local models are used by the pre-commit hook (`.githooks/pre-commit`, installed with `tools/install-hooks.sh`). Without the models the renderer refuses to run rather than commit a bare-board picture.

Both the local hook and CI call `tools/update_board_artifacts.py`:

- **Local commit / PR branch**: the hook runs it with `--staged`. It reads the board/schematic/project files from the Git index (the exact tree being committed), regenerates the 3D renders, the date-pinned schematic PDF, and the deterministic interactive BOM, then stages `Images/`, `Build/Schematic_Lamoka1-DEV-board.pdf` and `HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html`. Every local commit is therefore already PR-ready.
- **Determinism**: the schematic PDF has its `/CreationDate` and `/ModDate` pinned; the iBOM is generated from a snapshot with a fixed board mtime (`2000-01-01 00:00:00 UTC`, `TZ=UTC`); the 3D render gate compares top and bottom views visually (`DIFF_FLOOR`/`MIN_CHANGED`) so renderer sampling noise never rewrites committed images, while bottom-layer-only edits still refresh every render. A PR from the same tree regenerates identical bytes and passes the stale-artifact check.

A fork pull request never touches the laptop. Fork PRs run only the hosted `fork-check` job, which fails when a board edit arrives without new renders.

## What the workflow does

`.github/workflows/board-checks.yml`, job `board`:

1. **Board artifacts** — `python3 tools/update_board_artifacts.py` regenerates `Images/` (top/bottom/iso + WebP + rotating GIFs), the date-pinned `Build/Schematic_Lamoka1-DEV-board.pdf`, and the deterministic `HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html` (InteractiveHtmlBom at the pinned commit, cached under `~/.cache/ibom`). The 3D render gate always checks top and bottom views and writes all views only when one of them visibly changed.
2. **Stale-artifact check** — on a pull request, any difference in those generated files fails the job with `Generated board files are stale. Run the board checks locally and commit the result.` (normally impossible because the pre-commit hook already ran the same deterministic generator).

## Push vs pull request

- **Pr for every commit (recommended flow)**: commit locally on a branch (the pre-commit hook updates/verifies all artifacts), push the branch, open a PR. The PR job regenerates the same artifacts deterministically and fails if anything is stale. Approve and merge when green.
- **Push to `master` / merged PR**: the job commits any remaining regenerated files itself as `github-actions[bot]` with `[skip ci]`, so the artifacts in the repo always match the board.
- **Pull request from a branch in this repo**: same board job as above, but it **fails** instead of pushing if generated files differ from the PR commit.
- **Fork pull request**: hosted file check only (security: fork code must not run on the laptop).

## Run the checks yourself

From the repository root:

```sh
python3 tools/update_board_artifacts.py --staged   # exactly what pre-commit runs
python3 tools/update_board_artifacts.py            # working tree instead of index
```

Interactive BOM:

```sh
git init -q /tmp/ibom
git -C /tmp/ibom fetch -q --depth 1 https://github.com/openscopeproject/InteractiveHtmlBom.git 363d5df487cb7d9ed34d2e4b3288683835f00dce
git -C /tmp/ibom checkout -q FETCH_HEAD
INTERACTIVE_HTML_BOM_NO_DISPLAY=1 python3 /tmp/ibom/InteractiveHtmlBom/generate_interactive_bom.py \
  --no-browser --dest-dir BOM --name-format Lamoka1-DEV-Brain "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_pcb"
```

## If the laptop is rebuilt

Settings → Actions → Runners → New self-hosted runner on this repository gives you the token and download. Configure it unattended with `--labels cactuslab`, then start it as a systemd user service pointing at `bin/runsvc.sh`. Keep the label `cactuslab`; the workflow selects runners by label.
