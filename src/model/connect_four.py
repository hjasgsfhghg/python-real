# 四子棋本体：棋盘、落子、胜负、候选列
ROWS, COLS = 6, 7
DRAW = -1
DIRECTIONS = ((0, 1, "h"), (1, 0, "v"), (1, 1, "s"), (1, -1, "b"))


class ConnectFourGame:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = []
        for i in range(ROWS):
            self.board.append([0] * COLS)
        self.current = 1
        self.winner = 0
        self.win_line = None
        self.cursor = COLS // 2
        self.moves = 0

    def find_drop_row(self, col):
        if col < 0 or col >= COLS:
            return -1
        for r in range(ROWS - 1, -1, -1):
            if self.board[r][col] == 0:
                return r
        return -1

    def available_columns(self):
        cols = []
        for c in range(COLS):
            if self.board[0][c] == 0:
                cols.append(c)
        return cols

    def check_win(self, row, col, player):
        # 四个方向数一数有没有连成四个
        for dr, dc, kind in DIRECTIONS:
            cells = [(row, col)]
            r = row + dr
            c = col + dc
            while 0 <= r < ROWS and 0 <= c < COLS and self.board[r][c] == player:
                cells.append((r, c))
                r = r + dr
                c = c + dc
            r = row - dr
            c = col - dc
            while 0 <= r < ROWS and 0 <= c < COLS and self.board[r][c] == player:
                cells.insert(0, (r, c))
                r = r - dr
                c = c - dc
            if len(cells) >= 4:
                return {"show": True, "type": kind,
                        "start": cells[0], "end": cells[-1]}
        return None

    def play_column(self, col, player=None):
        if self.winner:
            return False
        if player is None:
            player = self.current
        row = self.find_drop_row(col)
        if row < 0:
            return False

        self.board[row][col] = player
        self.moves += 1

        line = self.check_win(row, col, player)
        if line:
            self.winner = player
            self.win_line = line
        else:
            cols = self.available_columns()
            if len(cols) == 0:
                self.winner = DRAW
            else:
                self.current = 3 - player
        return True

    def move_cursor(self, delta):
        self.cursor = self.cursor + delta
        if self.cursor < 0:
            self.cursor = 0
        if self.cursor >= COLS:
            self.cursor = COLS - 1

    def set_cursor(self, col):
        if col >= 0 and col < COLS:
            self.cursor = col

    def snapshot(self):
        board_copy = []
        for row in self.board:
            board_copy.append(row[:])
        return {
            "board": board_copy,
            "current": self.current,
            "cursor": self.cursor,
            "winner": self.winner,
            "win_line": self.win_line,
            "moves": self.moves,
        }
