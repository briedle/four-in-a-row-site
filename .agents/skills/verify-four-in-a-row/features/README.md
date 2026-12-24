# Four-in-a-Row verification map

This directory is the maintained source for verifying the user-facing behavior of `index.html` (`Play Four-in-a-Row!`). Read this index before driving the app, then follow the matching feature file.

## Baseline preconditions

- Launch an isolated local instance from the project root:
  `uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py launch`
- Capture the printed `<run-id>` and verify readiness with:
  `uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py doctor --run <run-id>`
- Confirm `doctor` prints `PASS doctor` with a 6x7 board (42 cells), default players (`Human` vs `Computer`), default delay (`750` ms), and zero page or HTTP errors.
- Drive only the isolated instance started for `<run-id>` (or `--live` when explicitly verifying the published site).

## Driving conventions

- Start every journey from a fresh browser load of `index.html`.
- Interact only through visible page controls: column cells, dropdowns, number inputs, and buttons.
- Treat commands literally; replace only `<run-id>` with the ID from `launch`.
- Run `cleanup --run <run-id>` after every run, including failed runs. Cleanup stops only the recorded server PID and preserves all evidence.
- Windows commands noted in `SKILL.md` were not run on Windows.

## Proof and skip reporting

- Capture both the user action and the resulting state (`actions.jsonl`, DOM board grid, `*.aria.txt`, and `*.png` screenshots).
- Zero rows, zero cells, or zero discs placed after a click is a failure.
- Record the journey name, command, verdict, and evidence directory (`%LOCALAPPDATA%\four-in-a-row-verify\<run-id>\` on Windows, `~/.cache/four-in-a-row-verify/<run-id>/` on Linux).
- Report any unreachable entry point as unreached with the command tried and missing precondition; never claim it passed via another path.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing user-visible behavior, followed by four H2 sections in this order:

1. `Sub-features` lists short IDs with one line per behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with control_four_in_a_row.py` starts with `Preconditions:` and pairs each user action with an exact command and observable result.
4. `Gotchas` lists traps and known product bugs that can affect verification.

## Features

- [Human vs Human](./human-vs-human.md) covers two-player turns, gravity stacking, full-column alert, four-in-a-row win celebration, final-disc win, tie alert, and `New Game` reset.
- [Human vs Computer](./human-vs-computer.md) covers default Human vs Computer play, threat blocking, Computer win notification, post-win board reset, and Computer-first (`Computer` vs `Human`) play.
- [Computer vs Computer](./computer-vs-computer.md) covers automated computer self-play to completion and minimum delay clamping.
- [Board configuration and restart](./board-configuration.md) covers resizing rows and columns, playing on resized grids, and resetting via `New Game`, `Update Board Size`, and player selectors.
