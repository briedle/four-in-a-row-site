"use strict";
const MIN_BOARD_SIZE = 4;
const MAX_BOARD_SIZE = 10;
const DEFAULT_ROWS = 6;
const DEFAULT_COLUMNS = 7;

let board;
let boardView;
let game;
let notificationTimerId = null;
let activeCelebration = null;

function normalizeBoardDimension(value, fallback) {
    const parsed = typeof value === 'number' ? value : parseInt(value, 10);
    const base = Number.isFinite(parsed) ? Math.trunc(parsed) : fallback;
    return Math.min(MAX_BOARD_SIZE, Math.max(MIN_BOARD_SIZE, base));
}

// Get a function that initializes the board, boardView and Game once the 
// DOMContent has been loaded
function initializeEverything() {
    const rowsInput = document.getElementById('rows');
    const columnsInput = document.getElementById('columns');
    const newRows = normalizeBoardDimension(rowsInput.value, board ? board.rows : DEFAULT_ROWS);
    const newColumns = normalizeBoardDimension(columnsInput.value, board ? board.columns : DEFAULT_COLUMNS);
    rowsInput.value = String(newRows);
    columnsInput.value = String(newColumns);
    const newPlayer1Type = document.getElementById('player1-type-selector').value;
    const newPlayer2Type = document.getElementById('player2-type-selector').value;

    if (board) {
        board.reset(newRows, newColumns);
    } else {
        board = new ConnectFourBoard(newRows, newColumns);
    }
    if (boardView) {
        boardView.reset()
    } else {
        boardView = new ConnectFourBoardView(board)
    }
    if (game) {
        game.reset(newPlayer1Type, newPlayer2Type)
    } else {
        game = new ConnectFourGame(
            board, 
            boardView, 
            newPlayer1Type, 
            newPlayer2Type
        )
    }
}

document.addEventListener('DOMContentLoaded', initializeEverything);
document.getElementById('updateBoardSize').addEventListener('click', initializeEverything);
document.getElementById('new-game-button').addEventListener('click', initializeEverything);
document.getElementById('player1-type-selector').addEventListener('change', initializeEverything);
document.getElementById('player2-type-selector').addEventListener('change', initializeEverything);


class IllegalMoveError extends Error {
    constructor(message) {
        super(message); // Pass message to the parent Error class
        this.name = "IllegalMoveError"; // Custom name for the error type
    }
}


class GameHistory {
    constructor() {
        this.moves = []; // Array to store the history of moves
    }

    addMove(column, player, row) {
        // Each move is an object containing the column, player, and row
        this.moves.push({ column, player, row });
    }

    getLastMove() {
        // Retrieve the last move; returns undefined if no moves have been made
        return this.moves.length > 0 ? this.moves[this.moves.length - 1] : undefined;
    }

    undoLastMove() {
        // Remove the last move from the history
        return this.moves.pop();
    }

    reset() {
        // Clear the move history
        this.moves = [];
    }

    getMoveHistory() {
        // Return a copy of the move history
        return [...this.moves];
    }

    // Additional methods can be added here for more complex functionalities
    // like replaying the game from history, analyzing move patterns, etc.
}


class ConnectFourBoard {

    constructor(rows = DEFAULT_ROWS, columns = DEFAULT_COLUMNS) {
        this.boardViews = []; // observers of board
        this.rows = normalizeBoardDimension(rows, DEFAULT_ROWS);
        this.columns = normalizeBoardDimension(columns, DEFAULT_COLUMNS);
        // create board, the underlying data structure
        this.initializeBoard()
        // get the currently legal moves (which will be all columns at init)
        this.updateLegalMoves()  
        this.mostRecentMove = {row: null, column: null};
        this.mostRecentPlayer = null;
        // gameState will be either 'undecided', 'win' or 'draw'
        this.gameState = 'undecided'
        this.winner = null;
        this.winningCells = null;
        this.gameHistory = new GameHistory();
    }

    registerBoardView(boardView) {
        this.boardViews.push(boardView);
    }

    notifyBoardViews() {
        for (const boardView of this.boardViews) {
            boardView.updateBoardView();
        }
    }

    reset(rows, columns) {
        this.rows = normalizeBoardDimension(rows, this.rows);
        this.columns = normalizeBoardDimension(columns, this.columns);
        // Reinitialize the board
        this.initializeBoard();
        // Reset other state variables
        this.updateLegalMoves();
        this.mostRecentMove = {row: null, column: null};
        this.mostRecentPlayer = null;
        this.gameState = 'undecided';
        this.winner = null;
        this.winningCells = null;
        this.gameHistory = new GameHistory();
        // Notify the board views about the reset
        this.notifyBoardViews();
    }

    /**
     * This method (1) checks that proposed move is legal, (2) if it is, adds the move to board, (3) updates the boardView accordingly and (4) checks if the move causes a win or tie.
     * 
     * @param {number} column - the column where the move was attempted to be made
     * @param {number} player - the player number (1 or 2) attempting to make the move 
     * @returns -- need to think about this; it is going to need to return something like "illegal", "winner" or "tie" I think.
     */
    updateBoard(column, player) {
        // Make sure player is either 1 or 2
        if (player !== 1 && player !== 2) {
            throw new Error("Invalid value for 'player'. It must be 1 or 2.");
        }
        // Make sure the proposed move is legal (i.e. column exists and
        // is not filled up).  Note that the given move has not 
        // been added to the board yet, so we do not need to 
        // re-calculate which moves are legal.
        if (!this.legalMoves.includes(column)) {
            console.log("Illegal move. Try another column.");
            throw new IllegalMoveError('Illegal move. Column is likely full.');
        }
        // Add the move to the board and capture which row the move occurs in as well, so that it can then be added to BoardView
        const new_row = this.addMoveToBoard(column, player);
        // Update the most recent move (row, col) so that it can be used
        // by the boardView
        this.mostRecentMove = {row: new_row, column: column};
        this.mostRecentPlayer = player;
        this.gameHistory.addMove(column, player, new_row);
        // check for a win.  If there is a winner then, then updates gameState, winner and winningCells accordingly.
        this.checkWin(player);
        // update legal moves, and if no legal moves remain, then 
        // we want to return 'tie'
        this.updateLegalMoves()
        if (this.legalMoves.length === 0 && this.gameState === 'undecided') {
            this.gameState = 'tie';
        }
        // finally notify the boardView(s) about the board being updated.
        this.notifyBoardViews();
    }

    initializeBoard() {
        this.board = [];
        for (let i = 0; i < this.rows; i++) {
            let row = new Array(this.columns).fill(0); // Filling the row with 0s (empty spaces)
            this.board.push(row); // Adding the row at the beginning of the array
        }
    }

    updateLegalMoves() {
        this.legalMoves = [];
        for (let col = 0; col < this.board[0].length; col++) {
            // We only need to check the top row to see if a move is legal.
                if (this.board[0][col] === 0) {
                    this.legalMoves.push(col);
                }
            }
        }
    
    /** This method (1) based on the column, determines the first open row, (2) adds the given player's piece to this given (row, column) and (3) returns the row.
     * 
     * @param {number} column -- the number of the column where the move was made
     * @param {number} player -- the player number (either 1 or 2)
     * @returns {number} the row of where the piece landed
     */
    addMoveToBoard(column, player) {
        // Note to self:  This feels like it could be wrong.  This looks like it will be starting at the top of the board and, for that column,  if there is zero there it will make the move there.
        for (let row = this.board.length - 1; row >= 0; row--) {
            if (this.board[row][column] === 0) {
                this.board[row][column] = player;
                return row;
            }
        }
    }

    undoMove() {
        // Retrieve the last move
        const lastMove = this.gameHistory.undoLastMove();
    
        // Check if there is a move to undo
        if (lastMove) {
            // Remove the last piece placed
            this.board[lastMove.row][lastMove.column] = 0;
    
            // Revert the most recent move and player
            // If there are no more moves, reset these to null
            if (this.gameHistory.getMoveHistory().length > 0) {
                const previousMove = this.gameHistory.getLastMove();
                this.mostRecentMove = { row: previousMove.row, column: previousMove.column };
                this.mostRecentPlayer = previousMove.player;
            } else {
                this.mostRecentMove = { row: null, column: null };
                this.mostRecentPlayer = null;
            }
    
            // Reset game state
            // Here you may need to re-check for a winner if you're undoing a winning move
            // For simplicity, we'll set it to 'undecided', but consider more complex logic
            this.gameState = 'undecided';
            this.winner = null;
            this.winningCells = null;
    
            // Update legal moves as the last move's column is now available again
            if (!this.legalMoves.includes(lastMove.column)) {
                this.legalMoves.push(lastMove.column);
            }
    
            // If you have an observer pattern in place, notify the observers
            this.notifyBoardViews();
        }
    }
    
    /**
     * Checks whether `player` won the game.  If so, updates this.gameState to 'win', this.winner = player and updates this.winningCells to be the cells that caused the win.
     * @param {number} player The number of the player (either 1 or 2)
     * @returns 
     */
    checkWin(player) {
        // Check horizontal
        for (let row = 0; row < this.board.length; row++) {
            for (let col = 0; col < this.board[0].length - 3; col++) {
                if (
                    this.board[row][col] === player && 
                    this.board[row][col + 1] === player &&
                    this.board[row][col + 2] === player && 
                    this.board[row][col + 3] === player
                ) {
                    this.gameState = 'win';
                    this.winner = player;
                    this.winningCells = [
                        {row: row, column: col}, 
                        {row: row, column: col + 1}, 
                        {row: row, column: col + 2}, 
                        {row: row, column: col + 3}
                    ];

                }
            }
        }
        // Check vertical
        for (let col = 0; col < this.board[0].length; col++) {
            for (let row = 0; row < this.board.length - 3; row++) {
                if (
                    this.board[row][col] === player && 
                    this.board[row + 1][col] === player &&
                    this.board[row + 2][col] === player && 
                    this.board[row + 3][col] === player
                ) {
                    this.gameState = 'win';
                    this.winner = player;
                    this.winningCells = [
                        {row: row, column: col}, 
                        {row: row + 1, column: col}, 
                        {row: row + 2, column: col}, 
                        {row: row + 3, column: col}
                    ];
                }
            }
        }
        // Check diagonal (positive slope)
        for (let row = 0; row < this.board.length - 3; row++) {
            for (let col = 0; col < this.board[0].length - 3; col++) {
                if (
                    this.board[row][col] === player && 
                    this.board[row + 1][col + 1] === player &&
                    this.board[row + 2][col + 2] === player && 
                    this.board[row + 3][col + 3] === player
                ) {
                    this.gameState = 'win';
                    this.winner = player;
                    this.winningCells = [
                        {row: row, column: col}, 
                        {row: row + 1, column: col + 1}, 
                        {row: row + 2, column: col + 2}, 
                        {row: row + 3, column: col + 3}
                    ];
                }
            }
        }
    
        // Check diagonal (negative slope)
        for (let row = 3; row < this.board.length; row++) {
            for (let col = 0; col < this.board[0].length - 3; col++) {
                if (this.board[row][col] === player && 
                    this.board[row - 1][col + 1] === player &&
                    this.board[row - 2][col + 2] === player && 
                    this.board[row - 3][col + 3] === player
                ) {
                    this.gameState = 'win';
                    this.winner = player;
                    this.winningCells = [
                        {row: row, column: col}, 
                        {row: row - 1, column: col + 1}, 
                        {row: row - 2, column: col + 2}, 
                        {row: row - 3, column: col + 3}
                    ];
                }
            }
        }
        return false
    }

    /**
     * Creates a new instance of the ConnectFourBoard class with the same state as the current board.
     * @returns {ConnectFourBoard} A new ConnectFourBoard instance.
     */
    clone() {
        let newBoard = new ConnectFourBoard(this.rows, this.columns);
        
        // Explicitly copy the board state
        newBoard.board = this.board.map(row => [...row]);
    
        // Copy all other necessary properties
        newBoard.gameState = this.gameState;
        newBoard.legalMoves = [...this.legalMoves];
        newBoard.mostRecentMove = { ...this.mostRecentMove };
        newBoard.mostRecentPlayer = this.mostRecentPlayer;
        newBoard.winner = this.winner;
        newBoard.winningCells = this.winningCells ? this.winningCells.map(cell => ({ ...cell })) : null;
        // Do not copy the observers (boardViews)
        newBoard.boardViews = []; // Initialize with an empty array or appropriate value

        return newBoard;
    }
    
}


class ConnectFourBoardView {

    constructor(board, max_cell_size = 300) {
        this.board = board;
        this.max_cell_size = max_cell_size;
        this.initializeBoardView();
        board.registerBoardView(this);

    }

    reset() {
        this.boardView.innerHTML = '';
        this.initializeBoardView();
    }

    initializeBoardView() {
        this.boardView = document.getElementById('gameBoard');
        this.boardView.innerHTML = '';
    
        const bodyStyle = window.getComputedStyle(document.body);
        const horizontalInset =
            (parseFloat(bodyStyle.paddingLeft) || 0) +
            (parseFloat(bodyStyle.paddingRight) || 0) +
            (parseFloat(bodyStyle.borderLeftWidth) || 0) +
            (parseFloat(bodyStyle.borderRightWidth) || 0);
        const availableWidth = Math.max(160, document.documentElement.clientWidth - horizontalInset - 8);
        const boardTop = this.boardView.offsetTop;
        const newGameButton = document.getElementById('new-game-button');
        const buttonHeight = newGameButton ? newGameButton.getBoundingClientRect().height : 50;
        const bottomInset =
            (parseFloat(bodyStyle.paddingBottom) || 0) +
            (parseFloat(bodyStyle.borderBottomWidth) || 0) +
            20;
        const availableHeight = Math.max(220, window.innerHeight - boardTop - buttonHeight - bottomInset);
        const cellMargin = 4;
        const cellWidth = Math.floor(Math.max(
            16,
            Math.min(
                (availableWidth / this.board.columns) - cellMargin,
                (availableHeight / this.board.rows) - cellMargin,
                this.max_cell_size
            )
        ));
        const cellHeight = cellWidth;
        // console.log(`window.innerWidth: ${window.innerWidth}`)
        // console.log(`window.innerHeight: ${window.innerHeight}`)
        // console.log(`cell width: ${cellWidth}`)
        // console.log(`cell height: ${cellHeight}`)
    
        for (let row = 0; row < this.board.rows; row++) {
            const rowDiv = document.createElement('div');
            rowDiv.className = 'board-row';
    
            for (let col = 0; col < this.board.columns; col++) {
                const cellDiv = document.createElement('div');
                cellDiv.className = 'board-cell';
                cellDiv.style.width = `${cellWidth}px`;
                cellDiv.style.height = `${cellHeight}px`;
                cellDiv.dataset.column = col;
                rowDiv.appendChild(cellDiv);
            }
            this.boardView.appendChild(rowDiv);
        }
    }

    updateBoardView() {
        this.addMoveToBoardView();
        if (this.board.gameState === 'win') {
            this.highlightWinningCells();
        }
    }

    addMoveToBoardView() {
        if (this.board.mostRecentMove.row === null || this.board.mostRecentMove.column === null) {
            return;
        }
        let cell = document.querySelector(
            `.board-row:nth-child(${this.board.mostRecentMove.row + 1}) .board-cell:nth-child(${this.board.mostRecentMove.column + 1})`
        );
        if (!cell) {
            return;
        }
        if (this.board.mostRecentPlayer === 1) {
            cell.classList.add('player-1')
        } else {
            cell.classList.add('player-2')
        }
    }

    highlightWinningCells() {
        this.board.winningCells.forEach(cell => {
            let winningCellView = document.querySelector(
                `.board-row:nth-child(${cell.row + 1}) 
                .board-cell:nth-child(${cell.column + 1})`
            );
            winningCellView.classList.add('winning-cell');
        }) 
    }
}

// function addBoardListener(gameBoard, game) {
//     const boundHandleBoardClick = function(event) {
//         console.log('Board click listener triggered');
//         handleBoardClick(event, game);
//     };
//     gameBoard.addEventListener('click', boundHandleBoardClick);
//     // Optionally store the bound function on the game object to remove it later
//     game.boundHandleBoardClick = boundHandleBoardClick;
//     console.log('Board listener added');
// }

// function removeBoardListener(gameBoard, game) {
//     if (gameBoard && game.boundHandleBoardClick) {
//         gameBoard.removeEventListener('click', game.boundHandleBoardClick);
//         console.log('Board listener removed');
//         game.boundHandleBoardClick = null; // Clean up the reference
//     } else {
//         console.log('No board listener found to remove');
//     }
// }

// function handleBoardClick(event, game) {
//     if (event.target && event.target.matches('.board-cell')) {
//         // console.log(`click on something`)
//         // Take away any ability to affect board until after the current move
//         // has been accounted for.
//         var gameBoard = document.getElementById('gameBoard');
//         // Immediately remove the event listener to prevent further moves
//         removeBoardListener(gameBoard, game);
//         const clickedColumn = parseInt(event.target.dataset.column);
//         game.play(clickedColumn);

//     }
// }

class ConnectFourGame {

    constructor(board, boardView, player1Type, player2Type) {
        this.board = board;
        this.boardView = boardView;
        this.player1Type = player1Type;
        this.player2Type = player2Type;
        this.computerMoveTimeoutId = null;
        this.gameGeneration = 0;
        this.initializeComputerPlayers();
        this.currentPlayer = 1;
        this.currentPlayerType = this.player1Type;
        console.log(`current player: ${this.currentPlayer}`)
        console.log(`current player type: ${this.currentPlayerType}`)
        // Bind the event handler to this instance
        // this.boundHandleBoardClick = (event) => handleBoardClick(event, this);
        // Define resetListener as an arrow function so that 'this' is automatically 
        // bound to the ConnectFourGame instance
        // this.resetListener = () => {
        //     this.reset(this.player1Type, this.player2Type);
        //     var gameBoard = document.getElementById('gameBoard');
        //     gameBoard.removeEventListener('click', this.resetListener);
        // };
        // Define the click handler function as an arrow function so that 'this' is
        // automatically bound to the ConnectFourGame instance, even when
        // it is called by the event listener.
        this.handleBoardClick = (event) => {
            if (event.target && event.target.matches('.board-cell')) {
                const clickedColumn = parseInt(event.target.dataset.column);
                this.play(clickedColumn);
            }
        };
        // Create a bound version of reset that is always the same method,
        // so that we can then use it when we add or remove an event listener
        // that restarts the game once the game has completed.
        this.boundReset = this.reset.bind(this);
        this.updateListeners();
        if (this.currentPlayerType === 'computer') {
            this.executeComputerMove();
        }
    }

    cancelPendingComputerMove() {
        if (this.computerMoveTimeoutId !== null) {
            clearTimeout(this.computerMoveTimeoutId);
            this.computerMoveTimeoutId = null;
        }
    }

    reset(player1Type, player2Type) {
        this.gameGeneration += 1;
        this.cancelPendingComputerMove();
        clearNotification();
        clearWinningCelebration();
        if (!(player1Type instanceof Event)) {
            // Note: the logical OR operator returns the first truthy value.
            this.player1Type = player1Type || this.player1Type;
            this.player2Type = player2Type || this.player2Type;
        }
        this.initializeComputerPlayers();
        this.board.reset(); 
        this.boardView.reset();
        this.currentPlayer = 1;
        this.currentPlayerType = this.player1Type;
        // remove the event listener that resets the game upon a click on 
        // the board after a victory or tie.
        var gameBoard = document.getElementById('gameBoard');
        gameBoard.removeEventListener('click', this.boundReset);
        this.updateListeners();
        console.log(`current player: ${this.currentPlayer}`)
        console.log(`current player type: ${this.currentPlayerType}`)
        if (this.currentPlayerType === 'computer') {
            this.executeComputerMove();
        }
    }

    play(column) {
        console.log('play called')
        if (this.board.gameState !== 'undecided') {
            return;
        }
        // if (this.currentPlayerType === 'computer') {
        //     column = this.executeComputerMove();
        // }
        try {
            this.registerMove(column);
        } catch (error) {
            if (
                error instanceof IllegalMoveError &&
                this.currentPlayerType === 'human'
            ) { 
                // If the move was illegal, then I need to re-instantiate a listener
                this.updateListeners();
                return;
            }
        }
        console.log(
            `game history: ${JSON.stringify(this.board.gameHistory.getMoveHistory())}`
        );
        this.alertWinOrTie();

        if (this.board.gameState === 'undecided') {
            this.switchPlayers();
            // Note that triggerNextMove calls createComputerMove 
            // (assuming computer's turn), but this call to createComputerMove
            // is done with a delay, so the logs will say that 
            // triggerNextMove is finished, and then play is finished
            // and only after that is createComputerMove called.
            //  But the order in which these things were registered is 
            // different than the order in which they actually occur.
            if (this.currentPlayerType === 'computer') {
                this.executeComputerMove();
            }
        } else {
            // Stop accepting moves and wait for a single click to start a new game
            this.cancelPendingComputerMove();
            var gameBoard = document.getElementById('gameBoard');
            gameBoard.removeEventListener('click', this.handleBoardClick);
            gameBoard.addEventListener('click', this.boundReset);
        }
        console.log('play finished')
    }

    switchPlayers() {
        // Switch players and their types.
        this.currentPlayer = this.currentPlayer === 1 ? 2 : 1;
        this.currentPlayerType = this.currentPlayer === 1 
            ? this.player1Type 
            : this.player2Type;
        this.updateListeners();
        console.log(`current player: ${this.currentPlayer}`)
        console.log(`current player type: ${this.currentPlayerType}`)
    }

    
    updateListeners() {
        var gameBoard = document.getElementById('gameBoard');
        if (this.currentPlayerType === 'human') {
            // Directly attach the listener
            gameBoard.addEventListener('click', this.handleBoardClick);
            console.log('Board listener added');
        } else {
            // Directly remove the listener
            gameBoard.removeEventListener('click', this.handleBoardClick);
            console.log('Board listener removed');
        }
    }
    
    // resetListener() {
    //     this.reset(this.player1Type, this.player2Type);
    //     // Remove event listeners to prevent multiple resets
    //     var gameBoard = document.getElementById('gameBoard');
    //     gameBoard.removeEventListener('click', this.boundResetListener);
    // }
    
    executeComputerMove() {
        console.log('executeComputerMove called')
        this.cancelPendingComputerMove();
        if (this.currentPlayerType === 'computer' && this.board.gameState === 'undecided') {
            // Fetch the delay from the input element
            const requestedDelay = parseInt(document.getElementById('delay-time').value, 10);
            const minimumDelay = 100;
            const defaultDelay = 750; // Default delay if input is invalid
            // Use Math.max to ensure the delay is not less than the minimum
            const delay = Math.max(isNaN(requestedDelay) ? defaultDelay : requestedDelay, minimumDelay);
            const generation = this.gameGeneration;
    
            this.computerMoveTimeoutId = setTimeout(() => {
                this.computerMoveTimeoutId = null;
                // Ignore stale timers if the game reset, ended, or switched to human.
                if (
                    generation === this.gameGeneration &&
                    this.board.gameState === 'undecided' &&
                    this.currentPlayerType === 'computer'
                ) { 
                    const computerMove = this.calculateComputerMove();
                    this.play(computerMove);
                }
            }, delay);
        }
        // If it's a human player's turn, the next move will be triggered by a click event
        console.log('executeComputerMove finished')
    }

    calculateComputerMove() {
        // technically when the computer player is making random moves, then we 
        // don't need two computer players ever, but trying to make this extensible for 
        // if and when we can make more intelligent computer players.
        console.log('calculateComputerMove called')
        console.log(`ConnectFourGame.createComputerMove current player: ${this.currentPlayer}`)
        if (this.currentPlayer === 1) {
            return this.computerPlayer1.makeComputerMove();
        } else if (this.currentPlayer === 2) {
            return this.computerPlayer2.makeComputerMove();
        }
        console.log('calculateComputerMove finished')
    }


    registerMove(column) {
        // Try updating the board and if the move is illegal 
        // (and was made by a human), then add the board listener back and 
        // essentially try again, waiting for a legal board click.
        // I am not quite sure yet what to do if a computer player tries to
        // make an illegal move, but I don't think we need to worry about 
        // that right now.
        try {
            this.board.updateBoard(column, this.currentPlayer);
        } catch (error) {
            if (
                error instanceof IllegalMoveError &&
                this.currentPlayerType === 'human'
            ) {
                alert('This column is full!');
                throw error;
            }
            else if (
                error instanceof IllegalMoveError &&
                this.currentPlayerType === 'computer'
            ) {
                console.error("Computer player made an illegal move");
            }
        }
    }

    alertWinOrTie() {
        if (
            this.board.gameState === 'win' && 
            this.currentPlayerType === 'human'
        ) {
            new WinningCelebration(this.currentPlayer).showWinningModal();
        } else if (
            this.board.gameState === 'win' && 
            this.currentPlayerType === 'computer'
        ) {
            showNotification(`Player ${this.currentPlayer} Wins`);
        } else if (this.board.gameState === 'tie') {
            console.log("It's a cat's game!!!");
            alert("It's a cat's game!!!");
        }
        // Celebrate a human's victory, but don't reset board yet
        // because we don't want the player switching logic to 
        // cause issues.

    }

    initializeComputerPlayers() {
        this.computerPlayer1 = (this.player1Type === 'computer') 
            ? new ComputerPlayer(this.board, 1) 
            : null;
        this.computerPlayer2 = (this.player2Type === 'computer') 
            ? new ComputerPlayer(this.board, 2) 
            : null;
    }
}  


class ComputerPlayer {
    constructor(board, player) {
        this.board = board;
        this.player = player;
    }

    makeComputerMove() {
        console.log('ComputerPlayer.makeComputerMove called')
        console.log(`ComputerPlayer.makeComputerMove: ${this.player}`)
        // First, check if the AI has a winning move
        for (let move of this.board.legalMoves) {
            let boardCopy = this.board.clone();
            boardCopy.updateBoard(move, this.player);
            if (boardCopy.gameState === 'win') {
                return move; // AI wins with this move, so take it
            }
        }

        // Next, check if the opponent has a winning move and block it
        let opponent = this.player === 1 ? 2 : 1;
        for (let move of this.board.legalMoves) {
            let boardCopy = this.board.clone();
            boardCopy.updateBoard(move, opponent);
            if (boardCopy.gameState === 'win') {
                return move; // Block opponent's winning move
            }
        }
        let bestMove = null;
        let bestScore = -Infinity;
        let alpha = -Infinity;
        let beta = Infinity;
        let depth = 5; // Depth of the minimax algorithm; adjust as needed
    
        for (let move of this.board.legalMoves) {
            let boardCopy = this.board.clone();
            boardCopy.updateBoard(move, this.player);
            let score = this.minimax(boardCopy, depth, alpha, beta, false);
    
            if (score > bestScore) {
                bestScore = score;
                bestMove = move;
            }
        }  
        console.log('ComputerPlayer.makeComputerMove finished')
        return bestMove !== null ? bestMove : this.chooseRandomMove();
    }
    
    minimax(board, depth, alpha, beta, maximizingPlayer) {
        if (depth === 0 || board.gameState !== 'undecided') {
            return this.evaluateBoard(board);
        }
    
        if (maximizingPlayer) {
            let maxEval = -Infinity;
            for (let move of board.legalMoves) {
                let boardCopy = board.clone();
                boardCopy.updateBoard(move, this.player);
                let evaluation = this.minimax(boardCopy, depth - 1, alpha, beta, false);
                maxEval = Math.max(maxEval, evaluation);
                alpha = Math.max(alpha, evaluation);
                if (beta <= alpha) {
                    break;
                }
            }
            return maxEval;
        } else {
            let minEval = Infinity;
            let opponent = this.player === 1 ? 2 : 1;
            for (let move of board.legalMoves) {
                let boardCopy = board.clone();
                boardCopy.updateBoard(move, opponent);
                let evaluation = this.minimax(boardCopy, depth - 1, alpha, beta, true);
                minEval = Math.min(minEval, evaluation);
                beta = Math.min(beta, evaluation);
                if (beta <= alpha) {
                    break;
                }
            }
            return minEval;
        }
    }
    

    evaluateBoard(board) {
        let score = 0;
    
        // Heuristic 1: Center Column Control
        for (let row = 0; row < board.rows; row++) {
            if (board.board[row][Math.floor(board.columns / 2)] === this.player) {
                score += 3; // Higher score for center pieces
            }
        }
    
        // Heuristic 2: Horizontal Alignment
        for (let row = 0; row < board.rows; row++) {
            for (let col = 0; col < board.columns - 3; col++) {
                score += this.evaluatePosition(board, row, col, 0, 1);
            }
        }
    
        // Heuristic 3: Vertical Alignment
        for (let col = 0; col < board.columns; col++) {
            for (let row = 0; row < board.rows - 3; row++) {
                score += this.evaluatePosition(board, row, col, 1, 0);
            }
        }
    
        // Heuristic 4: Diagonal Alignment (Positive Slope)
        for (let row = 0; row < board.rows - 3; row++) {
            for (let col = 0; col < board.columns - 3; col++) {
                score += this.evaluatePosition(board, row, col, 1, 1);
            }
        }
    
        // Heuristic 5: Diagonal Alignment (Negative Slope)
        for (let row = 3; row < board.rows; row++) {
            for (let col = 0; col < board.columns - 3; col++) {
                score += this.evaluatePosition(board, row, col, -1, 1);
            }
        } 

        score += this.evaluateThreats(board);
        
        return score;
    }


    evaluateThreats(board) {
        let threatScore = 0;
        let opponent = this.player === 1 ? 2 : 1;
    
        // Check horizontal threats
        for (let row = 0; row < board.rows; row++) {
            for (let col = 0; col < board.columns - 3; col++) {
                if (this.checkThreat(board, row, col, 0, 1, opponent)) {
                    threatScore -= 50;
                }
            }
        }
    
        // Check vertical threats
        for (let col = 0; col < board.columns; col++) {
            for (let row = 0; row < board.rows - 3; row++) {
                if (this.checkThreat(board, row, col, 1, 0, opponent)) {
                    threatScore -= 50;
                }
            }
        }
    
        // Check diagonal threats (positive slope)
        for (let row = 0; row < board.rows - 3; row++) {
            for (let col = 0; col < board.columns - 3; col++) {
                if (this.checkThreat(board, row, col, 1, 1, opponent)) {
                    threatScore -= 50;
                }
            }
        }
    
        // Check diagonal threats (negative slope)
        for (let row = 3; row < board.rows; row++) {
            for (let col = 0; col < board.columns - 3; col++) {
                if (this.checkThreat(board, row, col, -1, 1, opponent)) {
                    threatScore -= 50;
                }
            }
        }
    
        return threatScore;
    }
    
    checkThreat(board, row, col, rowIncrement, colIncrement, opponent) {
        let opponentCount = 0;
        let emptyCount = 0;
    
        for (let i = 0; i < 4; i++) {
            let currentRow = row + i * rowIncrement;
            let currentCol = col + i * colIncrement;
    
            if (currentRow < 0 || currentRow >= board.rows || currentCol < 0 || currentCol >= board.columns) {
                continue; // Skip out-of-bound positions
            }
    
            if (board.board[currentRow][currentCol] === opponent) {
                opponentCount++;
            } else if (board.board[currentRow][currentCol] === 0) {
                emptyCount++;
            }
        }
    
        // Detect a threat (three in a row with an opening)
        return opponentCount === 3 && emptyCount === 1;
    }
    


    evaluatePosition(board, row, col, rowIncrement, colIncrement) {
        let playerCount = 0;
        let emptyCount = 0;
    
        for (let i = 0; i < 4; i++) {
            if (board.board[row + i * rowIncrement][col + i * colIncrement] === this.player) {
                playerCount++;
            } else if (board.board[row + i * rowIncrement][col + i * colIncrement] === 0) {
                emptyCount++;
            }
        }
    
        // Assign scores based on the number of player pieces and empty spaces in the sequence
        if (playerCount === 4) {
            return 100; // Highest score for 4 in a row
        } else if (playerCount === 3 && emptyCount === 1) {
            return 10; // High score for 3 in a row with an empty space for the 4th
        } else if (playerCount === 2 && emptyCount === 2) {
            return 5; // Moderate score for 2 in a row with spaces for the others
        }
    
        return 0;
    }
    
    

    chooseRandomMove() {
        let legalMoves = this.board.legalMoves;
        let randomIndex = Math.floor(Math.random() * legalMoves.length);
        return legalMoves[randomIndex];
    }
}


function logTurnStart(turnNumber) {
    console.log('%cStart of Turn ' + turnNumber, 'font-weight: bold; color: red; font-size: 16px;');
}


// class ComputerPlayer {
//     constructor(board, player) {
//         this.board = board;
//         this.player = player;
        
//     }

//     makeComputerMove() {
//         let legalMoves = this.board.legalMoves;

//         // Check if there's a winning move available
//         for (let move of legalMoves) {
//             // Make a copy of the board
//             let boardCopy = this.board.clone();
//             // Assume the opponent is the other player
//             let opponent = this.player === 1 ? 2 : 1;
//             boardCopy.updateBoard(move, opponent);
//             if (boardCopy.gameState === 'win') {
//                 return move; // Block the opponent's winning move
//             }

//             // Try the move
//             boardCopy.updateBoard(move, this.player);

//             // Check if the move is a winning one
//             if (boardCopy.gameState === 'win') {
//                 return move;
//             }
//         }

//         // If there's no winning move, make a random move
//         let randomIndex = Math.floor(Math.random() * legalMoves.length);
//         return legalMoves[randomIndex];
//     }
// }


function clearWinningCelebration() {
    if (activeCelebration) {
        activeCelebration.clear();
        activeCelebration = null;
    }
}

class WinningCelebration {

    constructor(player) {
        this.player = player;
        this.modalTimerId = null;
        this.balloonTimerIds = [];
        this.winnerMessage = null;
        this.balloons = [];
    }

    showWinningModal() {
        clearWinningCelebration();
        activeCelebration = this;
        const modal = document.getElementById("winning-modal");
        const modalContent = document.getElementById("modal-content");
    
        // Create a new element for the winning message
        const winnerMessage = document.createElement("div");
        winnerMessage.id = "winner-message";
        winnerMessage.textContent = `Player ${this.player} wins!! 🎉`;
        this.winnerMessage = winnerMessage;
    
        // Append the new element to the modal content
        modalContent.appendChild(winnerMessage);
    
        // Show the modal
        modal.style.display = "block";
    
        // You can add animations or other visual effects here
        this.addBalloons(10, 5000);
    
        // Close the modal after a delay (e.g., 5 seconds)
        this.modalTimerId = setTimeout(() => {
            this.clear();
            if (activeCelebration === this) {
                activeCelebration = null;
            }
        }, 5000);
    }

    clear() {
        if (this.modalTimerId !== null) {
            clearTimeout(this.modalTimerId);
            this.modalTimerId = null;
        }
        for (const timerId of this.balloonTimerIds) {
            clearTimeout(timerId);
        }
        this.balloonTimerIds = [];
        const modal = document.getElementById("winning-modal");
        if (modal && modal.style) {
            modal.style.display = "none";
        }
        const modalContent = document.getElementById("modal-content");
        if (this.winnerMessage && modalContent && this.winnerMessage.parentNode === modalContent) {
            modalContent.removeChild(this.winnerMessage);
        }
        this.winnerMessage = null;
        const balloonsContainer = document.getElementById("balloons-container");
        for (const balloon of this.balloons) {
            if (balloonsContainer && balloon.parentNode === balloonsContainer) {
                balloonsContainer.removeChild(balloon);
            }
        }
        this.balloons = [];
    }

    createBalloon() {
        const balloon = document.createElement("div");
        balloon.className = "balloon";
        // Create the string element
        const string = document.createElement("div");
        string.className = "string";
    
        // Append the string to the balloon
        balloon.appendChild(string);
        return balloon;
    }

    // Function to add balloons to the balloons container
    addBalloons(numBalloons, duration) {
        const balloonsContainer = document.getElementById("balloons-container");

        for (let i = 0; i < numBalloons; i++) {
            const balloon = this.createBalloon();
            this.balloons.push(balloon);
            balloonsContainer.appendChild(balloon);

            // Set a random position for each balloon within viewport bounds
            const maxX = Math.max(0, window.innerWidth - 60);
            const maxY = Math.max(0, window.innerHeight - 100);
            const randomX = Math.floor(Math.random() * maxX);
            const randomY = Math.floor(Math.random() * maxY);
            balloon.style.left = `${randomX}px`;
            balloon.style.top = `${randomY}px`;
            // Remove the balloon after the specified duration
            const timerId = setTimeout(() => {
                if (balloon.parentNode === balloonsContainer) {
                    balloonsContainer.removeChild(balloon);
                }
            }, duration);
            this.balloonTimerIds.push(timerId);
        }
    } 
}


function clearNotification() {
    if (notificationTimerId !== null) {
        clearTimeout(notificationTimerId);
        notificationTimerId = null;
    }
    const notification = document.getElementById('notification');
    if (notification && notification.style) {
        notification.style.display = 'none';
        notification.textContent = '';
    }
}


function showNotification(message, duration = 3000) {
    clearNotification();
    const notification = document.getElementById('notification');
    notification.textContent = message;
    notification.style.display = 'block';

    notificationTimerId = setTimeout(() => {
        notificationTimerId = null;
        notification.style.display = 'none';
        notification.textContent = '';
    }, duration);
}



// let t = new ConnectFourBoard(6, 7);
// let tView = new ConnectFourBoardView(t);
// t.updateBoard(1, 1);
// t.updateBoard(1, 2);
// t.updateBoard(2, 1);
// t.updateBoard(0, 1);
// console.log('Before winning move:');
// console.log(t.gameState);
// console.log(t.winner);
// console.log(t.winningCells);
// t.updateBoard(3, 1);
// console.log('After winnning move:')
// console.log(t.gameState);
// console.log(t.winner);
// console.log(t.winningCells);
// console.log(t.board);