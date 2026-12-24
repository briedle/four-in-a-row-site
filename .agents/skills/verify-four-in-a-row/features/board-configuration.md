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
- **Check default 6x7 grid and out-of-range clamping.** The driver confirms 6 rows and 42 cells fitting inside the page border (`01-default-6x7.png`), switches Player 2 to `human`, and tests out-of-range dimensions (`3x2` -> `4x4`, `12x15` -> `10x10`, blank x `0` -> `10x4`), confirming both the rendered grid and `#rows`/`#columns` input values clamp to `4`–`10`.
- **Resize to 4x5 and 10x10 on desktop.** The driver resizes to `4x5` (`02-resized-4x5.png`, disc at `(3, 4)`) and `10x10` (`03-resized-10x10.png`, disc at `(9, 9)`), confirming the `10x10` board and `New Game` button stay inside the page border at `1280x900` with no horizontal overflow.
- **Reset via `New Game` and player selector.** After restoring 6x7, the driver drops two discs and clicks `#new-game-button` (confirming 0 discs), then drops one disc and switches `#player2-type-selector` to `computer`. `04-reset-on-mode-change.png` confirms 0 discs remain.
- **Check phone viewport (`390x844`).** The driver reloads at `390x844` and verifies `6x7` (`05-phone-6x7.png`), `10x10` (`06-phone-10x10.png`), and the human win modal (`07-phone-win-modal.png`) fit inside the viewport and page border with no horizontal overflow.

## Gotchas

- Leaving `#rows` or `#columns` blank keeps the previous valid dimension and writes that value back into the input; numbers outside `4`–`10` clamp into range.
- Resizing the browser window does not recalculate cell pixel dimensions until `Update Board Size`, `New Game`, or a page reload runs.
