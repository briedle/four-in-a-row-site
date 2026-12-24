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
