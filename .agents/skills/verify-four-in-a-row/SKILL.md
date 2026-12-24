---
name: verify-four-in-a-row
description: Use before reporting a change to Four-in-a-Row as done, or to drive Four-in-a-Row in Chrome across friend games, computer games, board resizing, and restart controls.
---

# Verify Four-in-a-Row

Primary surface: `index.html` (`Play Four-in-a-Row!`), a static browser game served from the project root. (`oop.html` is a secondary legacy prototype; check it only when explicitly changing it.)

| Harness | Proves | Cannot prove |
| --- | --- | --- |
| **Local browser (`control_four_in_a_row.py` with `--run`)** | Real clicks, selectors, gravity, win/tie alerts, winning modal + balloons, computer responses, resizing, and resets on `index.html` | GitHub Pages hosting, cache freshness, or `oop.html` |
| **Live site (`--live`)** | What is currently published at `https://briedle.github.io/four-in-a-row-site/` | Unmerged local edits |
| **Rule unit tests (`node --test`)** | Board rules in `scripts/main.js` without a browser | Rendering, DOM events, dialogs, timers, or CSS |

Run local browser journeys for any change to `index.html`, `styles/style.css`, or `scripts/main.js`. Also run `node --test` for rule changes. Repeat affected journeys with `--live` only after deployment.

## Launch

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) and installed Chrome/Chromium. From the project root:

```sh
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py launch
```

`launch` starts an isolated local HTTP server on `127.0.0.1` with an ephemeral port, records its PID, port, and SHA-256 hashes of `index.html`, `styles/style.css`, and `scripts/main.js` in `state.json`, opens a fresh headless Chrome profile to confirm the 6x7 board (42 visible cells) and all controls render with zero page or HTTP errors, saves `launch.png` and `launch.aria.txt`, and prints `RUN_ID=<id>`, `URL=...`, `PID=<pid>`, `EVIDENCE=<dir>`, and `READY`. Pass `--root <path>` to target another checkout without copying the skill. Concurrent runs stay isolated.

Windows launch and PowerShell process/port checks below were **not run on Windows** (verified on Linux only).

## Doctor

Read-only check before driving or whenever behavior looks wrong:

```sh
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py doctor --run <run-id>
```

`doctor` confirms the recorded PID is alive, owns the recorded port (`Get-NetTCPConnection -LocalPort <port> -State Listen` on Windows, not run on Windows; `/proc/net/tcp` + `/proc/<pid>/fd` on Linux), matches the file hashes recorded at launch, serves HTTP 200 for `index.html`, `styles/style.css`, and `scripts/main.js`, and renders 42 non-zero `.board-cell` elements in headless Chrome with zero `pageerror`s. Require `PASS doctor` and exit 0. Use `--live` in place of `--run <run-id>` to check the published site.

Manual port-ownership check:
- Windows PowerShell (not run on Windows): `Get-NetTCPConnection -LocalPort <port> -State Listen | Select-Object LocalPort,OwningProcess`
- Linux bash: `ss -ltnp "sport = :<port>"`

## Drive

Run every affected journey from the [feature map](features/README.md):

```sh
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive human-vs-human --run <run-id>
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive human-vs-computer --run <run-id>
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive computer-vs-computer --run <run-id>
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive board-configuration --run <run-id>
```

Stable DOM handles on `index.html`: `#gameBoard`, `.board-row`, `.board-cell[data-column]`, `.player-1`, `.player-2`, `.winning-cell`, `#rows`, `#columns`, `#updateBoardSize`, `#player1-type-selector`, `#player2-type-selector`, `#delay-time`, `#new-game-button`, `#winning-modal`, `#winner-message`, `#balloons-container .balloon`, and `#notification`.

## Evidence

Artifacts stay outside the checkout:
- Windows (not run on Windows): `%LOCALAPPDATA%\four-in-a-row-verify\<run-id>\`
- Linux: `~/.cache/four-in-a-row-verify/<run-id>/`

Each run writes `state.json`, `actions.jsonl`, `server.log`, `launch.png`/`.aria.txt`, `doctor.png`/`.aria.txt`, and per-journey `<journey>/summary.json`, before/after `*.png` screenshots, and `*.aria.txt` snapshots. Inspect the PNGs and `actions.jsonl` even on a pass.

Proof standards:
- Exercise the real user path (clicks, selects, inputs). Never call internal setters or mutate `board`/`game` globals for proof.
- Capture the action and resulting state, not only the final screen; verify DOM board state, dialogs, and visual screenshots together.
- A drive that observed nothing fails. Zero cells, zero discs after clicks, or an empty page is a broken harness, not a pass.
- Trust a check only once it has gone red: prove new or regression checks fail against a checkout before the fix (`launch --root <scratch-worktree>`).
- Report an unreachable entry point as unreached with the attempted command and missing precondition, never as verified through another entry point.
- When an app bug breaks an expected path, keep the check honest and report the bug with exact reproduction steps rather than weakening assertions.

## Cleanup

Always stop the server started for `<run-id>`, including after failures:

```sh
uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py cleanup --run <run-id>
```

`cleanup` checks that the recorded PID still owns the recorded port, stops only that PID, removes temporary scratch files, and verifies `state.json`, `actions.jsonl`, and screenshots remain intact. Never kill processes by name (`taskkill /IM`, `Stop-Process -Name`, `pkill`).

Manual PID-only teardown if a run was interrupted (confirm the PID from `state.json` first):
- Windows PowerShell (not run on Windows): `Stop-Process -Id <pid>`
- Linux bash: `kill <pid>`

## Helpers

- [`scripts/control_four_in_a_row.py`](scripts/control_four_in_a_row.py): executable cross-platform `uv` script providing `launch`, `doctor`, `drive <journey>`, and `cleanup`. Pass `--chrome <path>` or set `FOUR_IN_A_ROW_CHROME` to override browser discovery.
- Run `/maintain-verification-skill` after gameplay, control, or layout changes to keep the feature map current.
