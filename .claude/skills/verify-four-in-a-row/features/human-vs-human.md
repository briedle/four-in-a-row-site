# Human vs Human

Human vs Human lets two players share the page, take alternating turns dropping blue and red discs into columns under gravity, handle full columns, celebrate a four-in-a-row win, detect a full-board tie, and start a fresh game.

## Sub-features

- `hvh-select` switches Player 2 from `Computer` to `Human` so both turns wait for clicks.
- `hvh-gravity` drops alternating Player 1 (blue) and Player 2 (red) discs to the lowest open cell in the clicked column.
- `hvh-full-column` alerts the player when clicking a full column without losing turn control.
- `hvh-win` highlights the four winning cells, shows the winning celebration modal (`Player 1 wins!! 🎉` or `Player 2 wins!! 🎉`) with 10 balloons, and auto-dismisses the modal after 5 seconds.
- `hvh-last-disc-win` counts a winning final disc that fills the last empty cell as a win rather than a tie.
- `hvh-tie` shows the `"It's a cat's game!!!"` alert when all cells fill without four in a row.
- `hvh-new-game` clears the board back to empty via the `New Game` button.

## How to get to it (user POV)

- Open `index.html`, keep `Player 1` on `Human`, and select `Human` in the `Player 2` dropdown.
- Click any cell in a column to drop the current player's disc.
- Choose `New Game` to clear the board at any time.

## Driving it with control_four_in_a_row.py

Preconditions:

- Local server is launched and `doctor --run <run-id>` prints `PASS doctor`.
- Page starts on `index.html` with a 6x7 empty board and zero page errors.

- **Run the friend-game journey.** Execute `uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive human-vs-human --run <run-id>`. The command prints `PASS drive human-vs-human` and writes screenshots, ARIA snapshots, and `summary.json` under `<evidence>/<run-id>/human-vs-human/`.
- **Switch to two humans and fill column 0.** The driver selects `human` in `#player2-type-selector` and clicks column 0 six times, then a seventh time. `02-full-column.png` and `actions.jsonl` show column 0 alternating `[2, 1, 2, 1, 2, 1]` from top to bottom and an alert dialog `"This columns is full!"`.
- **Reset and win horizontally.** The driver clicks `#new-game-button` (confirming 0 discs) and plays columns `0, 0, 1, 1, 2, 2, 3`. `03-player1-win.png` shows 4 highlighted `.winning-cell` squares on the bottom row, `#winning-modal` visible with `"Player 1 wins!! 🎉"`, and 10 `.balloon` elements, then auto-dismissing after 5 seconds.
- **Win on the final disc of a 4x4 board.** The driver resizes to `4` rows by `4` columns via `#updateBoardSize` and plays 16 alternating moves (`1, 0, 1, 1, 1, 0, 2, 0, 2, 2, 3, 3, 3, 3, 2, 0`). `04-last-disc-win.png` shows `"Player 2 wins!! 🎉"`, 4 `.winning-cell` highlights, and no tie alert.
- **Fill a 4x4 board to a tie.** After `New Game`, the driver plays 16 non-winning moves (`0, 3, 1, 3, 2, 1, 0, 1, 2, 2, 0, 0, 3, 1, 3, 2`). `05-tie-4x4.png` and `summary.json` confirm 8 blue discs, 8 red discs, 0 `.winning-cell`s, and the alert `"It's a cat's game!!!"`.

## Gotchas

- The full-column alert currently reads `"This columns is full!"` (typo in "columns").
- Known app bug: clicking the board after a human win or a tie resets the board, but also fires an extra move click first — re-triggering the winning modal + balloons on the newly empty board after a human win, or showing `"This columns is full!"` after a tie. Use `New Game` for a clean reset until fixed.
- The celebration modal stays open for 5 seconds and is not dismissed early by clicking `New Game`; wait for it to hide before taking clean post-reset screenshots.
- The modal winner text uses a fixed `150px` font size and visually overflows the modal card on desktop viewports.
