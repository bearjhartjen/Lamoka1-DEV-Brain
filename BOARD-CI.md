# Board CI

What runs automatically for this repository on every push and pull request, and how to run the same checks yourself.

## Where it runs

The KiCad work runs on `cactuslab-dev-brain`, the self-hosted GitHub Actions runner on this laptop (service `github-runner-dev-brain.service`, label `cactuslab`, starts at boot). It has to run locally because `HARDWARE/Kicad files/sym-lib-table` and the board's 3D models point into `~/Flamingo&Cactus/Lamoka1-NOTDISTRIBUTE`, which is deliberately not distributed. On a GitHub-hosted runner those paths do not exist and any ERC report, DRC report or render produced there would be wrong.

A fork pull request never touches the laptop. Fork PRs run only the hosted `fork-check` job, which fails when a board edit arrives without new renders.

## What the workflow does

`.github/workflows/board-checks.yml`, job `board`:

1. **ERC** — `kicad-cli sch erc --severity-all --output reports/erc.rpt`. This board has **6 known errors** today, so the job fails only when the count rises above 6.
2. **DRC** — `kicad-cli pcb drc --severity-all --output reports/drc.rpt`. **3 known errors**; fails above 3 and fails on any unconnected item.
3. **Schematic PDF** — re-exported to `Build/Schematic_Lamoka1-DEV-board.pdf` only when a `.kicad_sch` changed or the PDF is missing.
4. **3D renders** — `python3 tools/render_3d.py`. The script's top-view gate decides whether anything is written.
5. **Interactive BOM** — clones InteractiveHtmlBom at a pinned commit and regenerates the existing `HARDWARE/Kicad files/BOM/Lamoka1-DEV-Brain.html` headlessly, in place.

## Push vs pull request

- **Push to `master`**: the job commits the regenerated files itself as `github-actions[bot]` with `[skip ci]`, so the artifacts in the repo always match the board.
- **Pull request from a branch in this repo**: the job regenerates the same files and **fails** if they differ from what was committed, printing the command to run.
- **Fork pull request**: hosted file check only (security: fork code must not run on the laptop).

## The error baseline

The 6 ERC and 3 DRC errors are real and known, so CI is green today and only catches regressions. The full reports are always uploaded, so the known errors stay visible. When you fix some of them, lower `ERC_BASELINE` / `DRC_BASELINE` in `.github/workflows/board-checks.yml` and `tools/ci_gate.py` to match.

## Run the checks yourself

From the repository root:

```sh
mkdir -p reports
kicad-cli sch erc --severity-all --output reports/erc.rpt "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_sch"
kicad-cli pcb drc --severity-all --output reports/drc.rpt "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_pcb"
python3 tools/render_3d.py            # renders only if the top view changed
python3 tools/ci_gate.py              # the same checks CI uses, as a gate
```

Interactive BOM:

```sh
git clone --depth 1 https://github.com/openscopeproject/InteractiveHtmlBom /tmp/ibom
INTERACTIVE_HTML_BOM_NO_DISPLAY=1 python3 /tmp/ibom/InteractiveHtmlBom/generate_interactive_bom.py \
  --no-browser --dest-dir BOM --name-format Lamoka1-DEV-Brain "HARDWARE/Kicad files/Lamoka1-DEV-board.kicad_pcb"
```

The ERC and DRC reports land in `reports/`, which is git-ignored, and CI uploads them as a `board-reports` artifact.

## If the laptop is rebuilt

Settings → Actions → Runners → New self-hosted runner on this repository gives you the token and download. Configure it unattended with `--labels cactuslab`, then start it as a systemd user service pointing at `bin/runsvc.sh`. Keep the label `cactuslab`; the workflow selects runners by label.
