# Computer vs Computer

Computer vs Computer runs an automated game where both players are driven by the computer opponent using the configured move delay until one side connects four or the board ties.

## Sub-features

- `cvc-start` begins automated alternating turns as soon as both player selectors are set to `Computer`.
- `cvc-delay-clamp` accepts a delay input below `100` ms without crashing and continues paced automated play.
- `cvc-complete` plays to a valid four-in-a-row win (`Player 1 Wins` or `Player 2 Wins` notification with 4 `.winning-cell` highlights) or a tie alert.
- `cvc-stop` stops automated play cleanly when switching players back to `Human`.

## How to get to it (user POV)

- Set `Player 1` to `Computer` while `Player 2` is `Computer` (or select `Computer` in both dropdowns).
- Optionally adjust `Rows`, `Columns`, and `Delay between computer moves (ms)` before starting.

## Driving it with control_four_in_a_row.py

Preconditions:

- Local server is launched and `doctor --run <run-id>` prints `PASS doctor`.

- **Run the automated-play journey.** Execute `uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive computer-vs-computer --run <run-id>`. The command prints `PASS drive computer-vs-computer` and writes evidence under `<evidence>/<run-id>/computer-vs-computer/`.
- **Configure a 4x4 board and test `New Game` timer cancellation.** The driver sets `#rows` and `#columns` to `4`, clicks `#updateBoardSize`, confirms 16 cells (`01-ready-4x4.png`), sets `#delay-time` to `600`, switches both players to `computer`, clicks `#new-game-button` twice while moves are pending, waits for the first disc, then waits 350 ms (`< 600` ms delay). `01b-after-new-game-cancel.png` confirms only 1 disc landed (earlier timers were cancelled cleanly).
- **Start fast automated play and observe completion.** The driver enters `50` in `#delay-time` (below the 100 ms minimum), clicks `#new-game-button`, and waits for completion. `02-cvc-finished.png` and `summary.json` confirm both players dropped discs, zero page errors occurred, and the game ended in either 4 `.winning-cell` highlights with `Player 1 Wins`/`Player 2 Wins` or a tie alert.
- **Return to human control.** The driver switches both selectors to `human` and confirms the board clears to `(0, 0)` discs.

## Gotchas

- On larger boards (such as 6x7 or 10x10), Computer vs Computer runs many minimax turns and can take much longer than on 4x4; use 4x4 and a short delay for routine verification.
- Board clicks are disabled while computer players are active.
