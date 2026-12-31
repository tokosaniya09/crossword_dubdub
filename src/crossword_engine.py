"""
Deterministic 9x9 Crossword Construction Engine.

Uses backtracking search to place exactly `word_count` words (default 8)
into a 9x9 grid, enforcing:
- Connectivity of all placed words.
- Matching intersection letters.
- No unintended words (unbroken runs of letters in the grid).
- Grid boundaries.
- Minimum word length.
"""

from dataclasses import dataclass
from typing import List, Set, Tuple, Optional
from collections import defaultdict


class CrosswordEngine:
    def __init__(self, size: int = 9, word_count: int = 8, min_word_len: int = 3):
        self.size = size
        self.word_count = word_count
        self.min_word_len = min_word_len
        self.grid = [[" " for _ in range(size)] for _ in range(size)]
        self.placed: List[Tuple[int, int, str, str]] = []  # row, col, word, direction
        self.placed_set: Set[str] = set()

    def can_place(self, word: str, r: int, c: int, direction: str) -> bool:
        """Check if a word can be placed at (r,c) in the given direction."""
        if direction == "across":
            # Check bounds
            if c + len(word) > self.size:
                return False
            # Check left boundary
            if c > 0 and self.grid[r][c - 1] != " ":
                return False
            # Check right boundary
            if c + len(word) < self.size and self.grid[r][c + len(word)] != " ":
                return False
            # Check vertical neighbors
            for i, ch in enumerate(word):
                cell = self.grid[r][c + i]
                if cell != " " and cell != ch:
                    return False
                # Check above/below cells for unintended vertical words
                if cell == " ":
                    # Check if placing here would create an unintended vertical word
                    if r > 0 and self.grid[r - 1][c + i] != " ":
                        return False
                    if r < self.size - 1 and self.grid[r + 1][c + i] != " ":
                        return False
        else:  # down
            if r + len(word) > self.size:
                return False
            if r > 0 and self.grid[r - 1][c] != " ":
                return False
            if r + len(word) < self.size and self.grid[r + len(word)][c] != " ":
                return False
            for i, ch in enumerate(word):
                cell = self.grid[r + i][c]
                if cell != " " and cell != ch:
                    return False
                if cell == " ":
                    if c > 0 and self.grid[r + i][c - 1] != " ":
                        return False
                    if c < self.size - 1 and self.grid[r + i][c + 1] != " ":
                        return False
        return True

    def place(self, word: str, r: int, c: int, direction: str):
        if direction == "across":
            for i, ch in enumerate(word):
                self.grid[r][c + i] = ch
        else:
            for i, ch in enumerate(word):
                self.grid[r + i][c] = ch
        self.placed.append((r, c, word, direction))
        self.placed_set.add(word)

    def unplace(self, word: str, r: int, c: int, direction: str):
        if direction == "across":
            for i in range(len(word)):
                # Only clear if no other word uses this cell
                if not self._cell_used_by_other(r, c + i, word, direction):
                    self.grid[r][c + i] = " "
        else:
            for i in range(len(word)):
                if not self._cell_used_by_other(r + i, c, word, direction):
                    self.grid[r + i][c] = " "
        # Remove from placed
        self.placed = [p for p in self.placed if not (p[0] == r and p[1] == c and p[2] == word and p[3] == direction)]
        self.placed_set.discard(word)

    def _cell_used_by_other(self, r: int, c: int, word: str, direction: str) -> bool:
        for (pr, pc, pw, pd) in self.placed:
            if pr == r and pc == c and pw == word and pd == direction:
                continue
            if pd == "across":
                if pr == r and pc <= c < pc + len(pw):
                    return True
            else:
                if pc == c and pr <= r < pr + len(pw):
                    return True
        return False

    def is_connected(self) -> bool:
        """Check if all placed words are connected via shared cells."""
        if len(self.placed) <= 1:
            return True
        # Build adjacency graph based on shared cells
        adj = defaultdict(set)
        for i, (r1, c1, w1, d1) in enumerate(self.placed):
            for j, (r2, c2, w2, d2) in enumerate(self.placed):
                if i >= j:
                    continue
                if self._share_cell(r1, c1, w1, d1, r2, c2, w2, d2):
                    adj[i].add(j)
                    adj[j].add(i)
        # BFS from 0
        visited = set()
        stack = [0]
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            for nb in adj[node]:
                if nb not in visited:
                    stack.append(nb)
        return len(visited) == len(self.placed)

    def _share_cell(self, r1, c1, w1, d1, r2, c2, w2, d2) -> bool:
        cells1 = set()
        if d1 == "across":
            for i in range(len(w1)):
                cells1.add((r1, c1 + i))
        else:
            for i in range(len(w1)):
                cells1.add((r1 + i, c1))
        cells2 = set()
        if d2 == "across":
            for i in range(len(w2)):
                cells2.add((r2, c2 + i))
        else:
            for i in range(len(w2)):
                cells2.add((r2 + i, c2))
        return bool(cells1 & cells2)

    def all_intersections_valid(self) -> bool:
        # Already enforced during placement
        return True

    def has_unintended_words(self) -> bool:
        """Detect any unbroken horizontal/vertical run of letters >= min_word_len
        that is not part of a placed word."""
        # Horizontal runs
        for r in range(self.size):
            c = 0
            while c < self.size:
                if self.grid[r][c] != " ":
                    start = c
                    while c < self.size and self.grid[r][c] != " ":
                        c += 1
                    length = c - start
                    if length >= self.min_word_len:
                        # Check if this run matches a placed word
                        run_word = "".join(self.grid[r][start:c])
                        if run_word not in self.placed_set:
                            return True
                else:
                    c += 1
        # Vertical runs
        for c in range(self.size):
            r = 0
            while r < self.size:
                if self.grid[r][c] != " ":
                    start = r
                    while r < self.size and self.grid[r][c] != " ":
                        r += 1
                    length = r - start
                    if length >= self.min_word_len:
                        run_word = "".join(self.grid[rr][c] for rr in range(start, r))
                        if run_word not in self.placed_set:
                            return True
                else:
                    r += 1
        return False

    def solve(self, words: List[str], max_attempts: int = 100000) -> bool:
        """
        Attempt to place all words into the grid using backtracking.
        Returns True if a valid configuration is found.
        """
        words = [w for w in words if len(w) >= self.min_word_len]
        if len(words) < self.word_count:
            return False
        # Sort by length descending for better pruning
        words_sorted = sorted(words, key=lambda w: -len(w))
        # Try subsets of exactly word_count
        from itertools import combinations
        for combo in combinations(words_sorted, self.word_count):
            # Reset grid
            self.grid = [[" " for _ in range(self.size)] for _ in range(self.size)]
            self.placed = []
            self.placed_set = set()
            if self._backtrack(list(combo), 0):
                return True
        return False

    def _backtrack(self, words: List[str], idx: int) -> bool:
        if idx == len(words):
            # Check connectivity and no unintended words
            return self.is_connected() and not self.has_unintended_words()
        word = words[idx]
        if word in self.placed_set:
            return self._backtrack(words, idx + 1)
        # Try all positions and directions
        for r in range(self.size):
            for c in range(self.size):
                for direction in ("across", "down"):
                    if self.can_place(word, r, c, direction):
                        self.place(word, r, c, direction)
                        if self._backtrack(words, idx + 1):
                            return True
                        self.unplace(word, r, c, direction)
        return False

    def get_entries(self) -> List[dict]:
        """Return placed entries as list of dicts with row, col, word, direction."""
        return [
            {"row": r, "col": c, "word": w, "direction": d}
            for (r, c, w, d) in self.placed
        ]
