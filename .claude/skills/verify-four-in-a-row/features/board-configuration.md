# Board configuration and restart

Board configuration and restart lets a user customize grid rows and columns, rebuild a playable board of the chosen dimensions, and clear an in-progress board with `New Game` or by changing player types.

## Sub-features

- `config-default` loads a 6-row by 7-column grid (42 empty cells).
- `config-resize` rebuilds the grid to requested row and column counts (such as 4x5 and 10x10) when clicking `Update Board Size`, keeping every column playable.
- `config-new-game` clears all placed discs when clicking `New Game`.
- `config-mode-reset` clears placed discs automatically when changing `Player 1` or `Player 2`.

## How to get to it (user POV)

- Edit the `Rows` and `Columns` number inputs (documented range `4` to `10`) and choose `Update Board Size`.
- Choose `New Game` below the board to reset without changing dimensions.
- Change the `Player 1` or `Player 2` dropdown to reset into a new player pairing.

## Driving it with control_four_in_a_row.py

Preconditions:

- Local server is launched and `doctor --run <run-id>` prints `PASS doctor`.

- **Run the board-configuration journey.** Execute `uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive board-configuration --run <run-id>`. The command prints `PASS drive board-configuration` and writes evidence under `<evidence>/<run-id>/board-configuration/`.
- **Check default 6x7 grid and resize to 4x5.** The driver confirms 6 rows and 42 cells (`01-default-6x7.png`), switches Player 2 to `human`, fills `#rows=4` and `#columns=5`, clicks `#updateBoardSize`, confirms 4 rows and 20 cells, and clicks column 4. `02-resized-4x5.png` confirms a blue disc lands at bottom-right `(row 3, col 4)`.
- **Resize to 10x10.** The driver fills `#rows=10` and `#columns=10`, clicks `#updateBoardSize`, confirms 10 rows and 100 cells, and clicks column 9. `03-resized-10x10.png` confirms a blue disc lands at `(row 9, col 9)`.
- **Reset via `New Game` and player selector.** After restoring 6x7, the driver drops two discs and clicks `#new-game-button` (confirming 0 discs), then drops one disc and switches `#player2-type-selector` to `computer`. `04-reset-on-mode-change.png` confirms 0 discs remain.

## Gotchas

- Known app bug: `#rows` and `#columns` are not inside a `<form>` and `Update Board Size` does not enforce `min="4"` or `max="10"`. Entering `3` builds a 3x3 board where four-in-a-row is impossible; leaving a field blank silently keeps the previous dimension.
- Resizing the browser window does not recalculate cell pixel dimensions until `Update Board Size` or `New Game` is clicked.
- At 1280x900, the page `body` black border (`height: 100vh`) ends above the `New Game` button and cuts across the bottom row of a 10x10 board; scroll or use `full_page=True` screenshots to capture `New Game` alongside the board.
