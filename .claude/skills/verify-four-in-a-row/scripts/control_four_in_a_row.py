#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Launch, inspect, drive, and clean up isolated Four-in-a-Row verification runs."""

from __future__ import annotations

import argparse
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

WINDOWS = sys.platform == "win32"
APP_DIR = Path(__file__).resolve().parents[4]
LIVE_URL = "https://briedle.github.io/four-in-a-row-site/"
CORE_FILES = ("index.html", "styles/style.css", "scripts/main.js")
VIEWPORT = {"width": 1280, "height": 900}
ACTION_TIMEOUT_MS = 10_000
COMPUTER_TIMEOUT_MS = 25_000


def evidence_base() -> Path:
    if WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        base = Path.home() / ".cache"
    return base / "four-in-a-row-verify"


def new_run_id() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{os.getpid()}"


def run_dir(run_id: str) -> Path:
    return evidence_base() / run_id


def append_action(log_path: Path, event: str, **fields: Any) -> None:
    record = {"ts": datetime.now(UTC).isoformat(), "event": event, **fields}
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


def file_digests(root: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    for rel in CORE_FILES:
        target = root / rel
        if not target.is_file():
            raise FileNotFoundError(f"Missing required app file: {target}")
        digests[rel] = hashlib.sha256(target.read_bytes()).hexdigest()
    return digests


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if WINDOWS:
        proc = subprocess.run(
            ["pwsh.exe", "-NoProfile", "-NonInteractive", "-Command", f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{ 'ALIVE' }}"],
            capture_output=True,
            text=True,
            check=False,
        )
        return "ALIVE" in proc.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.is_file():
        try:
            fields = stat_path.read_text(encoding="utf-8", errors="replace").rsplit(")", 1)[-1].split()
            if fields and fields[0] == "Z":
                return False
        except OSError:
            pass
    return True


def pid_owns_port(pid: int, port: int) -> bool:
    if WINDOWS:
        proc = subprocess.run(
            [
                "pwsh.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                f"(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue).OwningProcess",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        owners = {int(tok) for tok in proc.stdout.split() if tok.isdigit()}
        return pid in owners

    inodes: set[str] = set()
    port_hex = f"{port:04X}"
    for table in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
        if not table.is_file():
            continue
        for line in table.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
            parts = line.split()
            if len(parts) < 10:
                continue
            local_addr, state, inode = parts[1], parts[3], parts[9]
            if state == "0A" and local_addr.endswith(f":{port_hex}"):
                inodes.add(inode)
    if not inodes:
        return False
    fd_dir = Path(f"/proc/{pid}/fd")
    if not fd_dir.is_dir():
        return False
    for entry in fd_dir.iterdir():
        try:
            target = os.readlink(entry)
        except OSError:
            continue
        match = re.fullmatch(r"socket:\[(\d+)\]", target)
        if match and match.group(1) in inodes:
            return True
    return False


def stop_pid(pid: int) -> bool:
    """Terminate one process by PID only and wait for it to exit."""
    if not pid_alive(pid):
        return True
    if WINDOWS:
        subprocess.run(
            ["pwsh.exe", "-NoProfile", "-NonInteractive", "-Command", f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue"],
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return True
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.1)
    if not WINDOWS:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return True
        time.sleep(0.2)
    return not pid_alive(pid)


def chrome_launch_options(chrome_path: str | None) -> dict[str, Any]:
    explicit = chrome_path or os.environ.get("FOUR_IN_A_ROW_CHROME")
    if explicit:
        return {"executable_path": explicit}
    if WINDOWS:
        return {"channel": "chrome"}
    for candidate in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(candidate)
        if found:
            return {"executable_path": found}
    return {"channel": "chrome"}


def http_get_ok(url: str) -> int:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        body = resp.read()
        if resp.status != 200 or not body:
            raise RuntimeError(f"Unexpected HTTP response {resp.status} (bytes={len(body)}) for {url}")
        return resp.status


def read_board(page: Any) -> list[list[int]]:
    return page.evaluate(
        """() => [...document.querySelectorAll('#gameBoard .board-row')].map(
            row => [...row.querySelectorAll('.board-cell')].map(cell =>
                cell.classList.contains('player-1') ? 1 :
                cell.classList.contains('player-2') ? 2 : 0
            )
        )"""
    )


def count_discs(page: Any) -> tuple[int, int]:
    return (
        page.locator("#gameBoard .board-cell.player-1").count(),
        page.locator("#gameBoard .board-cell.player-2").count(),
    )


def capture_evidence(page: Any, out_dir: Path, name: str, log_path: Path, **extra: Any) -> None:
    png_path = out_dir / f"{name}.png"
    aria_path = out_dir / f"{name}.aria.txt"
    page.screenshot(path=png_path, full_page=True)
    aria_text = page.locator("body").aria_snapshot()
    aria_path.write_text(aria_text + "\n", encoding="utf-8")
    p1, p2 = count_discs(page)
    append_action(
        log_path,
        "capture",
        name=name,
        png=str(png_path),
        aria=str(aria_path),
        rows=page.locator("#gameBoard .board-row").count(),
        cells=page.locator("#gameBoard .board-cell").count(),
        player1_discs=p1,
        player2_discs=p2,
        winning_cells=page.locator("#gameBoard .winning-cell").count(),
        board=read_board(page),
        **extra,
    )


def click_column(page: Any, col: int, log_path: Path) -> None:
    cell = page.locator(f'#gameBoard .board-row:first-child .board-cell[data-column="{col}"]')
    cell.click()
    append_action(log_path, "click_column", column=col)


def check_page_ready(page: Any, expected_rows: int = 6, expected_cols: int = 7) -> dict[str, Any]:
    title = page.title().strip()
    heading = page.locator("h1").inner_text().strip()
    rows = page.locator("#gameBoard .board-row").count()
    cells = page.locator("#gameBoard .board-cell").count()
    if title != "Play Four-in-a-Row!":
        raise AssertionError(f"Unexpected page title: {title!r}")
    if "Four-in-a-Row" not in heading:
        raise AssertionError(f"Unexpected page heading: {heading!r}")
    if rows != expected_rows or cells != expected_rows * expected_cols:
        raise AssertionError(f"Expected {expected_rows}x{expected_cols} board, got rows={rows}, cells={cells}")
    first_box = page.locator("#gameBoard .board-cell").first.bounding_box()
    if not first_box or first_box["width"] < 10 or first_box["height"] < 10:
        raise AssertionError(f"Board cells did not render with usable dimensions: {first_box}")
    for selector in (
        "#rows",
        "#columns",
        "#updateBoardSize",
        "#player1-type-selector",
        "#player2-type-selector",
        "#delay-time",
        "#new-game-button",
    ):
        if not page.locator(selector).is_visible():
            raise AssertionError(f"Expected control {selector} to be visible")
    return {
        "title": title,
        "heading": heading,
        "rows": rows,
        "cells": cells,
        "cell_box": first_box,
        "player1": page.locator("#player1-type-selector").input_value(),
        "player2": page.locator("#player2-type-selector").input_value(),
        "delay_ms": page.locator("#delay-time").input_value(),
    }


def check_layout_bounds(page: Any, label: str) -> dict[str, Any]:
    metrics = page.evaluate(
        """() => {
            const body = document.body;
            const bodyStyle = getComputedStyle(body);
            const bodyRect = body.getBoundingClientRect();
            const border = {
                top: parseFloat(bodyStyle.borderTopWidth) || 0,
                right: parseFloat(bodyStyle.borderRightWidth) || 0,
                bottom: parseFloat(bodyStyle.borderBottomWidth) || 0,
                left: parseFloat(bodyStyle.borderLeftWidth) || 0,
            };
            const rectOf = (el) => {
                const r = el.getBoundingClientRect();
                return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height };
            };
            const controls = [...document.querySelectorAll('.options-container input, .options-container select, .options-container button, .options-container label')];
            const maxControlRight = Math.max(0, ...controls.map(el => el.getBoundingClientRect().right));
            return {
                viewport: { width: window.innerWidth, height: window.innerHeight },
                docScrollWidth: document.documentElement.scrollWidth,
                body: rectOf(body),
                border,
                board: rectOf(document.getElementById('gameBoard')),
                newGame: rectOf(document.getElementById('new-game-button')),
                options: rectOf(document.querySelector('.options-container')),
                maxControlRight,
            };
        }"""
    )
    inner_left = metrics["body"]["left"] + metrics["border"]["left"]
    inner_right = metrics["body"]["right"] - metrics["border"]["right"]
    inner_bottom = metrics["body"]["bottom"] - metrics["border"]["bottom"]
    problems: list[str] = []
    if metrics["docScrollWidth"] > metrics["viewport"]["width"] + 1:
        problems.append(f"horizontal overflow: scrollWidth={metrics['docScrollWidth']} > viewport={metrics['viewport']['width']}")
    if metrics["maxControlRight"] > inner_right + 1:
        problems.append(f"controls overflow right border: maxControlRight={metrics['maxControlRight']:.1f} > innerRight={inner_right:.1f}")
    if metrics["board"]["left"] < inner_left - 1 or metrics["board"]["right"] > inner_right + 1:
        problems.append(f"board overflows horizontal border: board=({metrics['board']['left']:.1f}..{metrics['board']['right']:.1f}) vs inner=({inner_left:.1f}..{inner_right:.1f})")
    if metrics["board"]["bottom"] > inner_bottom + 1:
        problems.append(f"board crosses bottom border: board.bottom={metrics['board']['bottom']:.1f} > bodyInnerBottom={inner_bottom:.1f}")
    if metrics["newGame"]["right"] > inner_right + 1 or metrics["newGame"]["left"] < inner_left - 1:
        problems.append(f"New Game button overflows horizontal border: button=({metrics['newGame']['left']:.1f}..{metrics['newGame']['right']:.1f})")
    if metrics["newGame"]["bottom"] > inner_bottom + 1:
        problems.append(f"New Game button crosses bottom border: button.bottom={metrics['newGame']['bottom']:.1f} > bodyInnerBottom={inner_bottom:.1f}")
    if problems:
        raise AssertionError(f"Layout bounds failed for {label}: " + "; ".join(problems))
    return metrics


def check_modal_bounds(page: Any, label: str) -> dict[str, Any]:
    metrics = page.evaluate(
        """() => {
            const rectOf = (el) => {
                const r = el.getBoundingClientRect();
                return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height };
            };
            const modal = document.getElementById('winning-modal');
            const content = document.getElementById('modal-content');
            const msg = document.getElementById('winner-message');
            return {
                viewport: { width: window.innerWidth, height: window.innerHeight },
                docScrollWidth: document.documentElement.scrollWidth,
                modal: rectOf(modal),
                content: rectOf(content),
                message: rectOf(msg),
                messageScrollWidth: msg.scrollWidth,
                messageClientWidth: msg.clientWidth,
            };
        }"""
    )
    vw = metrics["viewport"]["width"]
    vh = metrics["viewport"]["height"]
    problems: list[str] = []
    if metrics["docScrollWidth"] > vw + 1:
        problems.append(f"horizontal overflow during win modal: scrollWidth={metrics['docScrollWidth']} > viewport={vw}")
    for name in ("modal", "content", "message"):
        r = metrics[name]
        if r["left"] < -1 or r["top"] < -1 or r["right"] > vw + 1 or r["bottom"] > vh + 1:
            problems.append(f"{name} overflows viewport {vw}x{vh}: {r}")
    c = metrics["content"]
    m = metrics["message"]
    if m["left"] < c["left"] - 1 or m["right"] > c["right"] + 1 or m["top"] < c["top"] - 1 or m["bottom"] > c["bottom"] + 1:
        problems.append(f"winner-message overflows modal-content: message={m} vs content={c}")
    if metrics["messageScrollWidth"] > metrics["messageClientWidth"] + 1:
        problems.append(f"winner-message text overflows horizontally: scrollWidth={metrics['messageScrollWidth']} > clientWidth={metrics['messageClientWidth']}")
    if problems:
        raise AssertionError(f"Winning modal bounds failed for {label}: " + "; ".join(problems))
    return metrics


def open_browser_session(url: str, out_dir: Path, log_path: Path, chrome_path: str | None, callback: Any) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    page_errors: list[str] = []
    http_errors: list[dict[str, Any]] = []
    failed_requests: list[dict[str, Any]] = []
    dialogs: list[str] = []
    browser_pids: list[int] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, **chrome_launch_options(chrome_path))
        try:
            cdp = browser.new_browser_cdp_session()
            try:
                proc_info = cdp.send("SystemInfo.getProcessInfo")
                browser_pids = [p["id"] for p in proc_info.get("processInfo", []) if "id" in p]
            finally:
                cdp.detach()
            append_action(log_path, "browser_launch", version=browser.version, pids=browser_pids, url=url)
            context = browser.new_context(viewport=VIEWPORT)
            page = context.new_page()
            page.set_default_timeout(ACTION_TIMEOUT_MS)
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("requestfailed", lambda req: failed_requests.append({"url": req.url, "failure": req.failure}))
            page.on("response", lambda resp: http_errors.append({"url": resp.url, "status": resp.status}) if resp.status >= 400 else None)

            def on_dialog(dialog: Any) -> None:
                dialogs.append(dialog.message)
                append_action(log_path, "dialog", type=dialog.type, message=dialog.message)
                dialog.accept()

            page.on("dialog", on_dialog)
            try:
                page.goto(url, wait_until="networkidle")
                result = callback(page, dialogs)
                if page_errors:
                    raise AssertionError(f"Uncaught page errors: {page_errors}")
                if http_errors:
                    raise AssertionError(f"HTTP errors: {http_errors}")
                if failed_requests:
                    raise AssertionError(f"Failed requests: {failed_requests}")
                return {
                    "result": result,
                    "dialogs": dialogs,
                    "page_errors": page_errors,
                    "http_errors": http_errors,
                    "failed_requests": failed_requests,
                    "browser_pids": browser_pids,
                }
            except Exception as exc:
                append_action(log_path, "error", reason=str(exc), page_errors=page_errors, http_errors=http_errors, dialogs=dialogs)
                try:
                    page.screenshot(path=out_dir / "failure.png", full_page=True)
                except Exception:
                    pass
                raise
            finally:
                context.close()
        finally:
            browser.close()
            append_action(log_path, "browser_close", disconnected=not browser.is_connected(), pids=browser_pids)


# --- Journeys ---


def journey_human_vs_human(page: Any, dialogs: list[str], out_dir: Path, log_path: Path) -> dict[str, Any]:
    check_page_ready(page)
    capture_evidence(page, out_dir, "01-initial", log_path)

    # Switch to Human vs Human.
    page.locator("#player2-type-selector").select_option("human")
    append_action(log_path, "select_option", selector="#player2-type-selector", value="human")

    # Fill column 0 to verify gravity stacking and full-column alert.
    for _ in range(6):
        click_column(page, 0, log_path)
    col0 = [row[0] for row in read_board(page)]
    if col0 != [2, 1, 2, 1, 2, 1]:
        raise AssertionError(f"Expected alternating gravity stack [2,1,2,1,2,1] in col 0, got {col0}")
    before_dialogs = len(dialogs)
    click_column(page, 0, log_path)
    if len(dialogs) != before_dialogs + 1 or dialogs[-1] != "This column is full!":
        raise AssertionError(f"Expected full-column alert 'This column is full!', got {dialogs[before_dialogs:]}")
    capture_evidence(page, out_dir, "02-full-column", log_path, dialog=dialogs[-1])

    # Reset via New Game button.
    page.locator("#new-game-button").click()
    append_action(log_path, "click", selector="#new-game-button")
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected empty board after New Game, got {count_discs(page)}")

    # Play horizontal four-in-a-row win for Player 1.
    for col in (0, 0, 1, 1, 2, 2, 3):
        click_column(page, col, log_path)
    modal_display = page.locator("#winning-modal").evaluate("el => getComputedStyle(el).display")
    winner_text = page.locator("#winner-message").inner_text().strip()
    balloons = page.locator("#balloons-container .balloon").count()
    winning_cells = page.locator("#gameBoard .winning-cell").count()
    capture_evidence(page, out_dir, "03-player1-win", log_path, winner_text=winner_text, balloons=balloons)
    if modal_display != "block" or "Player 1 wins" not in winner_text:
        raise AssertionError(f"Expected Player 1 winning modal, got display={modal_display!r}, text={winner_text!r}")
    if balloons != 10 or winning_cells != 4:
        raise AssertionError(f"Expected 10 balloons and 4 winning cells, got balloons={balloons}, winning_cells={winning_cells}")
    check_modal_bounds(page, "desktop-1280x900-win-modal")

    # Wait for 5s celebration auto-dismiss so DOM returns clean before next game.
    page.wait_for_function("() => getComputedStyle(document.getElementById('winning-modal')).display === 'none'", timeout=8000)
    append_action(log_path, "modal_dismissed")

    # Clicking the board after a human win must only start a new game (no extra disc, no re-triggered modal, no alert).
    before_dialogs = len(dialogs)
    click_column(page, 0, log_path)
    post_win_modal = page.locator("#winning-modal").evaluate("el => getComputedStyle(el).display")
    post_win_balloons = page.locator("#balloons-container .balloon").count()
    capture_evidence(page, out_dir, "03b-post-human-win-click-reset", log_path, modal=post_win_modal, balloons=post_win_balloons)
    if dialogs[before_dialogs:]:
        raise AssertionError(f"Clicking board after human win wrongly triggered alert dialog(s): {dialogs[before_dialogs:]}")
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected empty board after post-human-win board click, got {count_discs(page)}")
    if post_win_modal != "none" or post_win_balloons != 0:
        raise AssertionError(f"Clicking board after human win re-triggered celebration: modal={post_win_modal!r}, balloons={post_win_balloons}")
    click_column(page, 0, log_path)
    if count_discs(page) != (1, 0):
        raise AssertionError(f"Expected new game to accept Player 1 move after post-win reset, got {count_discs(page)}")

    # Play 4x4 last-disc win (move 16 fills the last empty cell AND completes Player 2's vertical four-in-a-row).
    page.locator("#rows").fill("4")
    page.locator("#columns").fill("4")
    page.locator("#updateBoardSize").click()
    append_action(log_path, "resize_board", rows=4, columns=4)
    check_page_ready(page, expected_rows=4, expected_cols=4)
    before_dialogs = len(dialogs)
    last_disc_win_moves = (1, 0, 1, 1, 1, 0, 2, 0, 2, 2, 3, 3, 3, 3, 2, 0)
    for col in last_disc_win_moves:
        click_column(page, col, log_path)
    last_modal = page.locator("#winning-modal").evaluate("el => getComputedStyle(el).display")
    last_win_cells = page.locator("#gameBoard .winning-cell").count()
    capture_evidence(page, out_dir, "04-last-disc-win", log_path, modal=last_modal, new_dialogs=dialogs[before_dialogs:])
    if dialogs[before_dialogs:]:
        raise AssertionError(f"Winning last disc wrongly triggered alert dialog(s): {dialogs[before_dialogs:]}")
    if last_modal != "block" or last_win_cells != 4:
        raise AssertionError(f"Expected winning modal and 4 winning cells on final disc, got modal={last_modal!r}, winning_cells={last_win_cells}")
    last_winner_text = page.locator("#winner-message").inner_text().strip()
    if "Player 2 wins" not in last_winner_text:
        raise AssertionError(f"Expected Player 2 win on final disc, got {last_winner_text!r}")

    # Play 4x4 tie (all 16 cells filled with no four-in-a-row); New Game must dismiss the win modal immediately.
    page.locator("#new-game-button").click()
    append_action(log_path, "click", selector="#new-game-button")
    if page.locator("#winning-modal").evaluate("el => getComputedStyle(el).display") != "none":
        raise AssertionError("Expected New Game to dismiss active winning modal immediately")
    if page.locator("#balloons-container .balloon").count() != 0:
        raise AssertionError("Expected New Game to clear celebration balloons immediately")
    before_dialogs = len(dialogs)
    tie_moves = (0, 3, 1, 3, 2, 1, 0, 1, 2, 2, 0, 0, 3, 1, 3, 2)
    for col in tie_moves:
        click_column(page, col, log_path)
    capture_evidence(page, out_dir, "05-tie-4x4", log_path, new_dialogs=dialogs[before_dialogs:])
    if len(dialogs) != before_dialogs + 1 or "cat's game" not in dialogs[-1].lower():
        raise AssertionError(f"Expected tie alert dialog, got {dialogs[before_dialogs:]}")
    if count_discs(page) != (8, 8) or page.locator("#gameBoard .winning-cell").count() != 0:
        raise AssertionError(f"Expected 8+8 discs and 0 winning cells on tie, got {count_discs(page)}")

    # Clicking the full board after a tie must only start a new game (no full-column alert, no extra disc).
    before_dialogs = len(dialogs)
    click_column(page, 0, log_path)
    capture_evidence(page, out_dir, "06-post-tie-click-reset", log_path, new_dialogs=dialogs[before_dialogs:])
    if dialogs[before_dialogs:]:
        raise AssertionError(f"Clicking board after tie wrongly triggered alert dialog(s): {dialogs[before_dialogs:]}")
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected empty board after post-tie board click, got {count_discs(page)}")

    return {
        "full_column_dialog": dialogs[0],
        "player1_win_text": winner_text,
        "last_disc_win_text": last_winner_text,
        "tie_dialog": dialogs[-1],
    }


def journey_human_vs_computer(page: Any, dialogs: list[str], out_dir: Path, log_path: Path) -> dict[str, Any]:
    ready = check_page_ready(page)
    if ready["player1"] != "human" or ready["player2"] != "computer":
        raise AssertionError(f"Expected default Human vs Computer, got {ready['player1']} vs {ready['player2']}")
    capture_evidence(page, out_dir, "01-initial", log_path)

    page.locator("#delay-time").fill("100")
    append_action(log_path, "fill", selector="#delay-time", value="100")

    # Drop three Player 1 discs in column 0; Computer must reply each turn and block the 4th vertical slot.
    for turn in range(1, 4):
        before_p2 = count_discs(page)[1]
        click_column(page, 0, log_path)
        page.wait_for_function(
            f"() => document.querySelectorAll('#gameBoard .board-cell.player-2').length > {before_p2}",
            timeout=COMPUTER_TIMEOUT_MS,
        )
        append_action(log_path, "computer_replied", turn=turn, discs=count_discs(page))

    col0 = [row[0] for row in read_board(page)]
    capture_evidence(page, out_dir, "02-computer-blocked", log_path, col0=col0)
    if col0[3:] != [1, 1, 1] or col0[2] != 2:
        raise AssertionError(f"Expected Computer (2) to block three vertical Player 1 discs in col 0, got col0={col0}")

    # Continue playing leftmost legal column until the game ends.
    human_moves = 3
    for _ in range(25):
        win_cells = page.locator("#gameBoard .winning-cell").count()
        notif_vis = page.locator("#notification").evaluate("el => getComputedStyle(el).display !== 'none'")
        modal_vis = page.locator("#winning-modal").evaluate("el => getComputedStyle(el).display !== 'none'")
        if win_cells > 0 or notif_vis or modal_vis or dialogs:
            break
        board = read_board(page)
        legal = [c for c in range(len(board[0])) if board[0][c] == 0]
        if not legal:
            break
        before_total = sum(count_discs(page))
        click_column(page, legal[0], log_path)
        human_moves += 1
        page.wait_for_function(
            f"""() =>
                document.querySelectorAll('#gameBoard .winning-cell').length > 0 ||
                getComputedStyle(document.getElementById('winning-modal')).display !== 'none' ||
                getComputedStyle(document.getElementById('notification')).display !== 'none' ||
                document.querySelectorAll('#gameBoard .player-1, #gameBoard .player-2').length >= {before_total + 2}
            """,
            timeout=COMPUTER_TIMEOUT_MS,
        )

    win_cells = page.locator("#gameBoard .winning-cell").count()
    notif_text = page.locator("#notification").inner_text().strip()
    capture_evidence(page, out_dir, "03-game-over", log_path, human_moves=human_moves, notification=notif_text)
    if win_cells != 4:
        raise AssertionError(f"Expected 4 highlighted winning cells at game end, got {win_cells}")
    if "Player 2 Wins" not in notif_text:
        raise AssertionError(f"Expected Computer win notification 'Player 2 Wins', got {notif_text!r}")

    # After a computer win, clicking the board resets cleanly to 0 discs with no celebration modal or lingering notification.
    click_column(page, 0, log_path)
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected clean reset after post-computer-win board click, got {count_discs(page)}")
    modal_after_reset = page.locator("#winning-modal").evaluate("el => getComputedStyle(el).display")
    if modal_after_reset != "none":
        raise AssertionError(f"Unexpected winning modal after post-computer-win reset: {modal_after_reset!r}")
    notif_after_reset = page.locator("#notification").evaluate("el => getComputedStyle(el).display")
    capture_evidence(page, out_dir, "03b-post-computer-win-reset", log_path, notification_display=notif_after_reset)
    if notif_after_reset != "none":
        raise AssertionError(f"Expected computer win notification to hide on new game reset, got display={notif_after_reset!r}")

    # Computer vs Human: Player 1 = Computer drops opening disc automatically, then Human replies.
    page.locator("#player2-type-selector").select_option("human")
    page.locator("#player1-type-selector").select_option("computer")
    append_action(log_path, "select_mode", player1="computer", player2="human")
    page.wait_for_function(
        "() => document.querySelectorAll('#gameBoard .board-cell.player-1').length === 1",
        timeout=COMPUTER_TIMEOUT_MS,
    )
    board = read_board(page)
    reply_col = 0 if board[0][0] == 0 else 1
    click_column(page, reply_col, log_path)
    page.wait_for_function(
        "() => document.querySelectorAll('#gameBoard .board-cell.player-1').length === 2",
        timeout=COMPUTER_TIMEOUT_MS,
    )
    capture_evidence(page, out_dir, "04-computer-first", log_path)
    if count_discs(page) != (2, 1):
        raise AssertionError(f"Expected (2, 1) discs in Computer vs Human exchange, got {count_discs(page)}")

    return {"blocked_col0": col0, "human_moves": human_moves, "notification": notif_text, "cvh_discs": count_discs(page)}


def journey_computer_vs_computer(page: Any, dialogs: list[str], out_dir: Path, log_path: Path) -> dict[str, Any]:
    check_page_ready(page)
    page.locator("#rows").fill("4")
    page.locator("#columns").fill("4")
    page.locator("#updateBoardSize").click()
    check_page_ready(page, expected_rows=4, expected_cols=4)
    capture_evidence(page, out_dir, "01-ready-4x4", log_path)
    # Pressing New Game repeatedly while a computer move is pending must cancel earlier timers (no overlapping moves).
    page.locator("#delay-time").fill("600")
    page.locator("#player2-type-selector").select_option("computer")
    page.locator("#player1-type-selector").select_option("computer")
    append_action(log_path, "select_mode", player1="computer", player2="computer", delay=600)
    page.wait_for_timeout(150)
    page.locator("#new-game-button").click()
    append_action(log_path, "click", selector="#new-game-button", note="cancel pending move 1")
    page.wait_for_timeout(150)
    page.locator("#new-game-button").click()
    append_action(log_path, "click", selector="#new-game-button", note="cancel pending move 2")
    page.wait_for_function(
        "() => document.querySelectorAll('#gameBoard .player-1, #gameBoard .player-2').length >= 1",
        timeout=COMPUTER_TIMEOUT_MS,
    )
    page.wait_for_timeout(350)
    overlap_discs = sum(count_discs(page))
    capture_evidence(page, out_dir, "01b-after-new-game-cancel", log_path, discs_after_cancel=overlap_discs)
    if overlap_discs != 1:
        raise AssertionError(f"Overlapping computer moves after New Game: expected 1 disc after first turn + 350ms (< 600ms delay), got {overlap_discs}")

    # Enter a value below 100ms to confirm minimum delay clamping works without error.
    page.locator("#delay-time").fill("50")
    page.locator("#new-game-button").click()
    append_action(log_path, "start_fast_cvc", delay=50)

    page.wait_for_function(
        """() =>
            document.querySelectorAll('#gameBoard .winning-cell').length === 4 ||
            getComputedStyle(document.getElementById('notification')).display !== 'none' ||
            document.querySelectorAll('#gameBoard .player-1, #gameBoard .player-2').length === 16
        """,
        timeout=30_000,
    )
    p1, p2 = count_discs(page)
    win_cells = page.locator("#gameBoard .winning-cell").count()
    notif_text = page.locator("#notification").inner_text().strip()
    capture_evidence(page, out_dir, "02-cvc-finished", log_path, notification=notif_text, dialogs=dialogs)
    if p1 == 0 or p2 == 0:
        raise AssertionError(f"Expected both computers to drop discs, got p1={p1}, p2={p2}")
    if win_cells != 4 and not dialogs:
        raise AssertionError(f"Expected either a 4-cell win or tie dialog, got win_cells={win_cells}, notif={notif_text!r}")
    if win_cells == 4 and not re.fullmatch(r"Player [12] Wins", notif_text):
        raise AssertionError(f"Expected 'Player 1 Wins' or 'Player 2 Wins', got {notif_text!r}")

    # Switch back to Human vs Human to stop any further computer timers cleanly.
    page.locator("#player1-type-selector").select_option("human")
    page.locator("#player2-type-selector").select_option("human")
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected empty board after mode switch, got {count_discs(page)}")
    return {"discs_after_cancel": overlap_discs, "p1_discs": p1, "p2_discs": p2, "winning_cells": win_cells, "notification": notif_text}


def journey_board_configuration(page: Any, dialogs: list[str], out_dir: Path, log_path: Path) -> dict[str, Any]:
    check_page_ready(page, expected_rows=6, expected_cols=7)
    page.locator("#player2-type-selector").select_option("human")
    capture_evidence(page, out_dir, "01-default-6x7", log_path)
    check_layout_bounds(page, "desktop-1280x900-6x7")

    # Out-of-range dimensions must clamp to 4..10 and show the clamped numbers in the inputs.
    for req_rows, req_cols, exp_rows, exp_cols in (
        ("3", "2", 4, 4),
        ("12", "15", 10, 10),
        ("", "0", 10, 4),
    ):
        page.locator("#rows").fill(req_rows)
        page.locator("#columns").fill(req_cols)
        page.locator("#updateBoardSize").click()
        append_action(log_path, "resize_board_clamped", requested=[req_rows, req_cols], expected=[exp_rows, exp_cols])
        check_page_ready(page, expected_rows=exp_rows, expected_cols=exp_cols)
        shown_rows = page.locator("#rows").input_value()
        shown_cols = page.locator("#columns").input_value()
        if shown_rows != str(exp_rows) or shown_cols != str(exp_cols):
            raise AssertionError(
                f"Expected inputs to display clamped size ({exp_rows}, {exp_cols}), got ({shown_rows!r}, {shown_cols!r})"
            )

    # Resize to 4x5 and confirm moves land at the bottom row.
    page.locator("#rows").fill("4")
    page.locator("#columns").fill("5")
    page.locator("#updateBoardSize").click()
    append_action(log_path, "resize_board", rows=4, columns=5)
    check_page_ready(page, expected_rows=4, expected_cols=5)
    click_column(page, 4, log_path)
    board_4x5 = read_board(page)
    capture_evidence(page, out_dir, "02-resized-4x5", log_path)
    if board_4x5[3][4] != 1:
        raise AssertionError(f"Expected disc at bottom-right (3,4) on 4x5 board, got {board_4x5}")

    # Resize to 10x10 max documented size and confirm rightmost column works and fits inside the page border.
    page.locator("#rows").fill("10")
    page.locator("#columns").fill("10")
    page.locator("#updateBoardSize").click()
    append_action(log_path, "resize_board", rows=10, columns=10)
    check_page_ready(page, expected_rows=10, expected_cols=10)
    click_column(page, 9, log_path)
    board_10x10 = read_board(page)
    capture_evidence(page, out_dir, "03-resized-10x10", log_path)
    if board_10x10[9][9] != 1:
        raise AssertionError("Expected disc at bottom-right (9,9) on 10x10 board")
    check_layout_bounds(page, "desktop-1280x900-10x10")

    # Restore 6x7, verify player selector change and New Game both reset mid-game discs.
    page.locator("#rows").fill("6")
    page.locator("#columns").fill("7")
    page.locator("#updateBoardSize").click()
    check_page_ready(page, expected_rows=6, expected_cols=7)
    click_column(page, 3, log_path)
    click_column(page, 3, log_path)
    if count_discs(page) != (1, 1):
        raise AssertionError(f"Expected (1, 1) discs before New Game reset, got {count_discs(page)}")
    page.locator("#new-game-button").click()
    append_action(log_path, "click", selector="#new-game-button")
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected empty board after New Game, got {count_discs(page)}")

    click_column(page, 2, log_path)
    page.locator("#player2-type-selector").select_option("computer")
    append_action(log_path, "select_option", selector="#player2-type-selector", value="computer")
    capture_evidence(page, out_dir, "04-reset-on-mode-change", log_path)
    if count_discs(page) != (0, 0):
        raise AssertionError(f"Expected empty board after switching Player 2 selector, got {count_discs(page)}")

    # Phone viewport (390x844): verify fresh load 6x7, 10x10, and win modal all fit cleanly inside border and viewport.
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload(wait_until="networkidle")
    check_page_ready(page, expected_rows=6, expected_cols=7)
    capture_evidence(page, out_dir, "05-phone-6x7", log_path, viewport="390x844")
    check_layout_bounds(page, "phone-390x844-6x7")

    page.locator("#player2-type-selector").select_option("human")
    page.locator("#rows").fill("10")
    page.locator("#columns").fill("10")
    page.locator("#updateBoardSize").click()
    check_page_ready(page, expected_rows=10, expected_cols=10)
    capture_evidence(page, out_dir, "06-phone-10x10", log_path, viewport="390x844")
    check_layout_bounds(page, "phone-390x844-10x10")

    for col in (0, 0, 1, 1, 2, 2, 3):
        click_column(page, col, log_path)
    capture_evidence(page, out_dir, "07-phone-win-modal", log_path, viewport="390x844")
    check_modal_bounds(page, "phone-390x844-win-modal")

    return {
        "tested_sizes": ["6x7", "4x4 (clamped)", "10x10 (clamped)", "10x4 (clamped)", "4x5", "10x10"],
        "viewports": ["1280x900", "390x844"],
        "resets": ["updateBoardSize", "new-game-button", "player-selector"],
    }


JOURNEYS = {
    "human-vs-human": journey_human_vs_human,
    "human-vs-computer": journey_human_vs_computer,
    "computer-vs-computer": journey_computer_vs_computer,
    "board-configuration": journey_board_configuration,
}


# --- Commands ---


def cmd_serve(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    ready_file = Path(args.ready_file)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, fmt: str, *msg_args: Any) -> None:
            sys.stdout.write(f"{datetime.now(UTC).isoformat()} {self.address_string()} {fmt % msg_args}\n")
            sys.stdout.flush()

    class LocalServer(http.server.ThreadingHTTPServer):
        allow_reuse_address = True

    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = LocalServer(("127.0.0.1", args.port), handler)
    actual_port = httpd.server_address[1]

    def handle_term(_signum: int, _frame: Any) -> None:
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, handle_term)
    if hasattr(signal, "SIGINT"):
        signal.signal(signal.SIGINT, handle_term)

    tmp_ready = ready_file.with_suffix(".tmp")
    tmp_ready.write_text(json.dumps({"pid": os.getpid(), "port": actual_port}), encoding="utf-8")
    tmp_ready.replace(ready_file)
    try:
        httpd.serve_forever()
    except SystemExit:
        pass
    finally:
        httpd.server_close()
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    digests = file_digests(root)
    run_id = args.run or new_run_id()
    out = run_dir(run_id)
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "actions.jsonl"
    ready_file = out / "ready.json"
    server_log = out / "server.log"

    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "_serve",
        "--root",
        str(root),
        "--port",
        str(args.port),
        "--ready-file",
        str(ready_file),
    ]
    kwargs: dict[str, Any] = {"stdin": subprocess.DEVNULL}
    if WINDOWS:
        # DETACHED_PROCESS would let uv's Python open a visible console.
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True

    with server_log.open("ab") as log_handle:
        proc = subprocess.Popen(cmd, stdout=log_handle, stderr=log_handle, **kwargs)

    pid = proc.pid
    try:
        deadline = time.monotonic() + 10.0
        while not ready_file.is_file():
            if proc.poll() is not None:
                raise RuntimeError(f"Local server exited early with code {proc.returncode}; see {server_log}")
            if time.monotonic() > deadline:
                raise TimeoutError(f"Timed out waiting for local server ready file {ready_file}")
            time.sleep(0.05)

        ready_info = json.loads(ready_file.read_text(encoding="utf-8"))
        port = int(ready_info["port"])
        pid = int(ready_info["pid"])
        url = f"http://127.0.0.1:{port}/index.html"

        for rel in CORE_FILES:
            http_get_ok(f"http://127.0.0.1:{port}/{rel}")

        def verify_launch(page: Any, _dialogs: list[str]) -> dict[str, Any]:
            info = check_page_ready(page)
            capture_evidence(page, out, "launch", log_path)
            return info

        session = open_browser_session(url, out, log_path, args.chrome, verify_launch)
        state = {
            "run_id": run_id,
            "pid": pid,
            "port": port,
            "url": url,
            "root": str(root),
            "files_sha256": digests,
            "started_at": datetime.now(UTC).isoformat(),
            "evidence_dir": str(out),
            "ready_check": session["result"],
        }
        (out / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        append_action(log_path, "launch_ready", run_id=run_id, pid=pid, port=port, url=url)
    except Exception:
        stop_pid(pid)
        raise
    finally:
        ready_file.unlink(missing_ok=True)

    print(f"RUN_ID={run_id}")
    print(f"URL={url}")
    print(f"PID={pid}")
    print(f"EVIDENCE={out}")
    print("READY")
    return 0


def load_state(run_id: str) -> tuple[Path, dict[str, Any]]:
    out = run_dir(run_id)
    state_path = out / "state.json"
    if not state_path.is_file():
        raise FileNotFoundError(f"No state.json for run {run_id} at {state_path}")
    return out, json.loads(state_path.read_text(encoding="utf-8"))


def cmd_doctor(args: argparse.Namespace) -> int:
    if args.live:
        run_id = args.run or f"live-{new_run_id()}"
        out = run_dir(run_id)
        out.mkdir(parents=True, exist_ok=True)
        url = LIVE_URL
        log_path = out / "actions.jsonl"
        for rel in CORE_FILES:
            http_get_ok(f"{LIVE_URL.rstrip('/')}/{rel}")
    else:
        out, state = load_state(args.run)
        log_path = out / "actions.jsonl"
        pid = int(state["pid"])
        port = int(state["port"])
        root = Path(state["root"])
        url = state["url"]
        if not pid_alive(pid):
            raise RuntimeError(f"Server PID {pid} is not running")
        if not pid_owns_port(pid, port):
            raise RuntimeError(f"Port {port} is not owned by server PID {pid}")
        current_digests = file_digests(root)
        if current_digests != state["files_sha256"]:
            raise RuntimeError("App files changed on disk since launch; run cleanup and launch again")
        for rel in CORE_FILES:
            http_get_ok(f"http://127.0.0.1:{port}/{rel}")
        append_action(log_path, "doctor_server_ok", pid=pid, port=port, root=str(root))

    def verify_doctor(page: Any, _dialogs: list[str]) -> dict[str, Any]:
        info = check_page_ready(page)
        capture_evidence(page, out, "doctor", log_path)
        return info

    session = open_browser_session(url, out, log_path, args.chrome, verify_doctor)
    append_action(log_path, "doctor_pass", url=url, info=session["result"])
    print(f"EVIDENCE={out}")
    print(f"URL={url}")
    print("PASS doctor")
    return 0


def cmd_drive(args: argparse.Namespace) -> int:
    if args.live:
        run_id = args.run or f"live-{new_run_id()}"
        out = run_dir(run_id)
        out.mkdir(parents=True, exist_ok=True)
        url = LIVE_URL
    else:
        out, state = load_state(args.run)
        pid = int(state["pid"])
        port = int(state["port"])
        if not pid_alive(pid) or not pid_owns_port(pid, port):
            raise RuntimeError(f"Run {args.run} server (PID {pid}, port {port}) is not healthy; run doctor or launch")
        url = state["url"]

    journey_name = args.journey
    journey_dir = out / journey_name
    journey_dir.mkdir(parents=True, exist_ok=True)
    log_path = out / "actions.jsonl"

    def run_journey(page: Any, dialogs: list[str]) -> dict[str, Any]:
        return JOURNEYS[journey_name](page, dialogs, journey_dir, log_path)

    session = open_browser_session(url, journey_dir, log_path, args.chrome, run_journey)
    summary = {"journey": journey_name, "url": url, "status": "pass", **session}
    (journey_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    append_action(log_path, "drive_pass", journey=journey_name, summary=str(journey_dir / "summary.json"))
    print(f"EVIDENCE={journey_dir}")
    print(f"PASS drive {journey_name}")
    return 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    out, state = load_state(args.run)
    log_path = out / "actions.jsonl"
    pid = int(state["pid"])
    port = int(state["port"])
    was_running = pid_alive(pid)
    owned_port = pid_owns_port(pid, port) if was_running else False

    if was_running and not owned_port:
        raise RuntimeError(f"Refusing to stop PID {pid}: it no longer owns port {port}")

    stopped = stop_pid(pid) if was_running else True
    if not stopped:
        raise RuntimeError(f"Failed to stop server PID {pid}")

    # Remove only scratch files; preserve all evidence artifacts.
    (out / "ready.json").unlink(missing_ok=True)
    append_action(log_path, "cleanup", pid=pid, port=port, was_running=was_running, stopped=stopped)

    preserved = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    if "state.json" not in preserved or "actions.jsonl" not in preserved:
        raise RuntimeError(f"Evidence missing after cleanup in {out}: {preserved}")
    print(f"STOPPED_PID={pid}")
    print(f"EVIDENCE_PRESERVED={out}")
    print(f"EVIDENCE_FILES={len(preserved)}")
    print("PASS cleanup")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("_serve", help=argparse.SUPPRESS)
    p_serve.add_argument("--root", required=True)
    p_serve.add_argument("--port", type=int, default=0)
    p_serve.add_argument("--ready-file", required=True)

    p_launch = sub.add_parser("launch", help="Start an isolated local HTTP server and verify initial render")
    p_launch.add_argument("--root", type=Path, default=APP_DIR, help="Path to the four-in-a-row-site directory")
    p_launch.add_argument("--port", type=int, default=0, help="Localhost port (0 picks an ephemeral free port)")
    p_launch.add_argument("--run", help="Optional custom run ID")
    p_launch.add_argument("--chrome", help="Optional path to Chrome or Chromium executable")

    p_doctor = sub.add_parser("doctor", help="Read-only health check on a launched server or the live site")
    g_doc = p_doctor.add_mutually_exclusive_group(required=True)
    g_doc.add_argument("--run", help="Run ID printed by launch")
    g_doc.add_argument("--live", action="store_true", help="Check the public GitHub Pages deployment")
    p_doctor.add_argument("--chrome", help="Optional path to Chrome or Chromium executable")

    p_drive = sub.add_parser("drive", help="Drive one mapped user journey in headless Chrome")
    p_drive.add_argument("journey", choices=sorted(JOURNEYS))
    g_drv = p_drive.add_mutually_exclusive_group(required=True)
    g_drv.add_argument("--run", help="Run ID printed by launch")
    g_drv.add_argument("--live", action="store_true", help="Drive the public GitHub Pages deployment")
    p_drive.add_argument("--chrome", help="Optional path to Chrome or Chromium executable")

    p_clean = sub.add_parser("cleanup", help="Stop the run's local server by PID while keeping all evidence")
    p_clean.add_argument("--run", required=True, help="Run ID printed by launch")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    handlers = {
        "_serve": cmd_serve,
        "launch": cmd_launch,
        "doctor": cmd_doctor,
        "drive": cmd_drive,
        "cleanup": cmd_cleanup,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
