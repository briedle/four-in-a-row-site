"use strict";
// The game's rules, without a browser. Run with: node --test
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// main.js is a plain page script, so give it just enough of a page to load.
const element = { addEventListener() {} };
const page = vm.createContext({
    console: { log() {} },
    document: { addEventListener() {}, getElementById: () => element },
});
vm.runInContext(readFileSync(join(__dirname, "main.js"), "utf8"), page);
const Board = vm.runInContext("ConnectFourBoard", page);

/** Drop discs into these columns, player 1 first, taking turns. */
function play(columns, board = new Board(6, 7)) {
    columns.forEach((column, turn) => board.updateBoard(column, (turn % 2) + 1));
    return board;
}

test("a disc lands on the lowest free row, and the next one lands on top of it", () => {
    const { board } = play([3, 3]);
    assert.equal(board[5][3], 1);
    assert.equal(board[4][3], 2);
});

for (const [line, columns, winner] of [
    ["across", [0, 0, 1, 1, 2, 2, 3], 1],
    ["down", [0, 1, 0, 1, 0, 1, 6, 1], 2],
    ["diagonally up", [0, 1, 1, 2, 2, 3, 2, 3, 3, 6, 3], 1],
    ["diagonally down", [6, 5, 5, 4, 4, 3, 4, 3, 3, 0, 3], 1],
]) {
    test(`four in a row ${line} wins, and three don't`, () => {
        assert.equal(play(columns.slice(0, -1)).gameState, "undecided");
        const board = play(columns);
        assert.equal(board.gameState, "win");
        assert.equal(board.winner, winner);
        assert.equal(board.winningCells.length, 4);
    });
}

test("a full column refuses another disc", () => {
    const board = play([0, 0, 0, 0, 0, 0]);
    assert.throws(() => board.updateBoard(0, 1), { name: "IllegalMoveError" });
});

test("undo takes the last disc back and opens its column again", () => {
    const board = play([0, 0, 0, 0, 0, 0]);
    board.undoMove();
    assert.equal(board.board[0][0], 0);
    assert.ok(board.legalMoves.includes(0));
});

for (const [ending, player, winner] of [["win", 1, 1], ["tie", 2, null]]) {
    test(`the disc that fills the board can end the game in a ${ending}`, () => {
        const board = new Board(4, 4);
        board.board = [
            [0, 2, 2, 1],
            [1, 2, 2, 1],
            [1, 2, 1, 2],
            [1, 1, 1, 2],
        ];
        board.updateBoard(0, player);
        assert.equal(board.gameState, ending);
        assert.equal(board.winner, winner);
    });
}

test("board dimensions clamp to 4..10 and keep valid fallback on invalid input", () => {
    const small = new Board(2, 3);
    assert.equal(small.rows, 4);
    assert.equal(small.columns, 4);
    assert.equal(small.board.length, 4);
    assert.equal(small.board[0].length, 4);

    const large = new Board(12, 15);
    assert.equal(large.rows, 10);
    assert.equal(large.columns, 10);

    small.reset(0, 99);
    assert.equal(small.rows, 4);
    assert.equal(small.columns, 10);

    small.reset(Number.NaN, undefined);
    assert.equal(small.rows, 4);
    assert.equal(small.columns, 10);
});

test("reset cancels a pending computer move so computer turns do not overlap", () => {
    const timers = new Map();
    let nextId = 1;
    const fakeEl = {
        value: "500",
        style: {},
        textContent: "",
        addEventListener() {},
        removeEventListener() {},
        querySelectorAll: () => [],
    };
    const ctx = vm.createContext({
        console: { log() {}, error() {} },
        document: { addEventListener() {}, getElementById: () => fakeEl },
        setTimeout(fn) {
            const id = nextId++;
            timers.set(id, fn);
            return id;
        },
        clearTimeout(id) {
            timers.delete(id);
        },
        Event: class FakeEvent {},
    });
    vm.runInContext(readFileSync(join(__dirname, "main.js"), "utf8"), ctx);
    const CtxBoard = vm.runInContext("ConnectFourBoard", ctx);
    const CtxGame = vm.runInContext("ConnectFourGame", ctx);
    const b = new CtxBoard(4, 4);
    const view = { reset() {}, updateBoardView() {} };
    const g = new CtxGame(b, view, "computer", "computer");
    assert.equal(timers.size, 1);
    g.reset("computer", "computer");
    g.reset("computer", "computer");
    assert.equal(timers.size, 1, "old pending computer move timers should be cancelled on reset");
    const pending = [...timers.entries()];
    timers.clear();
    for (const [, fn] of pending) fn();
    assert.equal(b.gameHistory.getMoveHistory().length, 1);
});

