"""四子棋核心逻辑，从 GameBoard.vue 迁移而来。

纯 Python，只依赖标准库；不认识 Qt、不认识网络。
"""

from __future__ import annotations

ROWS, COLS = 6, 7
DRAW = -1
DIRECTIONS = ((0, 1, "h"), (1, 0, "v"), (1, 1, "s"), (1, -1, "b"))

Board = list[list[int]]


def make_board() -> Board:
    return [[0] * COLS for _ in range(ROWS)]


class ConnectFourGame:
    """一局四子棋：棋盘、轮次、胜负、获胜连线。

    winner: 0 进行中 / 1 红方 / 2 黄方 / -1 平局
    (Vue 里平局用 3，这里按现有 view 的约定改成 -1。)
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.board: Board = make_board()
        self.current = 1
        self.winner = 0
        self.win_line: dict | None = None
        self.cursor = COLS // 2
        self.moves = 0

    def find_drop_row(self, col: int) -> int:
        """返回该列棋子会落在哪一行（row 0 在顶部），列满返回 -1。"""
        if not 0 <= col < COLS:
            return -1
        for r in range(ROWS - 1, -1, -1):
            if self.board[r][col] == 0:
                return r
        return -1

    def available_columns(self) -> list[int]:
        return [c for c in range(COLS) if self.board[0][c] == 0]

    def check_win(self, row: int, col: int, player: int) -> dict | None:
        """检查最后落子是否形成四连，返回连线信息供 view 画白线。"""
        for dr, dc, kind in DIRECTIONS:
            cells = [(row, col)]
            r, c = row + dr, col + dc
            while 0 <= r < ROWS and 0 <= c < COLS and self.board[r][c] == player:
                cells.append((r, c))
                r += dr
                c += dc
            r, c = row - dr, col - dc
            while 0 <= r < ROWS and 0 <= c < COLS and self.board[r][c] == player:
                cells.insert(0, (r, c))
                r -= dr
                c -= dc
            if len(cells) >= 4:
                return {
                    "show": True,
                    "type": kind,
                    "start": cells[0],
                    "end": cells[-1],
                }
        return None

    def play_column(self, col: int, player: int | None = None) -> bool:
        """在 col 列落子。成功返回 True；游戏结束或列满返回 False。"""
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
        elif not self.available_columns():
            self.winner = DRAW
        else:
            self.current = 3 - player
        return True

    def move_cursor(self, delta: int) -> None:
        """手势/键盘左右移动候选列。"""
        self.cursor = max(0, min(COLS - 1, self.cursor + delta))

    def set_cursor(self, col: int) -> None:
        if 0 <= col < COLS:
            self.cursor = col

    def snapshot(self) -> dict:
        """给 presenter 取的只读快照，字段对齐现有 view。"""
        return {
            "board": [row[:] for row in self.board],
            "current": self.current,
            "cursor": self.cursor,
            "winner": self.winner,
            "win_line": self.win_line,
            "moves": self.moves,
        }

    def copy_board(self) -> Board:
        return [row[:] for row in self.board]


if __name__ == "__main__":
    game = ConnectFourGame()
    for col in (3, 3, 4, 4, 5, 5, 6):
        game.play_column(col)
    for row in game.board:
        print(" ".join(str(v) for v in row))
    print("winner:", game.winner, "win_line:", game.win_line)
