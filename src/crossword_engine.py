"""
Deterministic 9x9 Crossword Construction Engine.

Uses backtracking search to place exactly `word_count` words (default 8)
into a 9x9 grid, enforcing:
- Bounded search via `max_attempts`.
- Strict connectivity and intersection validation.
- No same-direction overlapping.
- Exact grid entry position tracking for unintended words.
- Proper handling of duplicate words (ensuring distinct word entries).
- Grid boundaries and minimum word length.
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
        self.placed_cells: Set[Tuple[int, int, str, str]] = set() # (r, c, word, direction)
        self.attempts = 0

    def can_place(self, word: str, r: int, c: int, direction: str) -> bool:
        """Check if a word can be placed at (r,c) in the given direction without violating rules."""
        if len(word) < self.min_word_len:
            return False

        if direction == "across":
            if c + len(word) > self.size:
                return False
            # Check left boundary
            if c > 0 and self.grid[r][c - 1] != " ":
                return False
            # Check right boundary
            if c + len(word) < self.size and self.grid[r][c + len(word)] != " ":
                return False

            has_intersection = False
            for i, ch in enumerate(word):
                cell = self.grid[r][c + i]
                if cell != " ":
                    if cell != ch:
                        return False
                    has_intersection = True
                else:
                    # Check above/below cells for unintended vertical words
                    if r > 0 and self.grid[r - 1][c + i] != " ":
                        return False
                    if r < self.size - 1 and self.grid[r + 1][c + i] != " ":
                        return False

            # If more than 1 word placed, must intersect at least one existing word (unless first word)
            if len(self.placed) > 0 and not has_intersection:
                return False

            # Check same-direction overlap or adjacent parallel collision
            for (pr, pc, pw, pd) in self.placed:
                if pd == "across":
                    # Check if same row and overlapping or adjacent column ranges
                    if pr == r:
                        # Check overlap or touch
                        p_start = pc
                        p_end = pc + len(pw) - 1
                        my_start = c
                        my_end = c + len(word) - 1
                        if not (my_end < p_start - 1 or my_start > p_end + 1):
                            return False
                else:
                    # Down word crossing across
                    pass

        else:  # down
            if r + len(word) > self.size:
                return False
            if r > 0 and self.grid[r - 1][c] != " ":
                return False
            if r + len(word) < self.size and self.grid[r + len(word)][c] != " ":
                return False

            has_intersection = False
            for i, ch in enumerate(word):
                cell = self.grid[r + i][c]
                if cell != " ":
                    if cell != ch:
                        return False
                    has_intersection = True
                else:
                    if c > 0 and self.grid[r + i][c - 1] != " ":
                        return False
                    if c < self.size - 1 and self.grid[r + i][c + 1] != " ":
                        return False

            if len(self.placed) > 0 and not has_intersection:
                return False

            for (pr, pc, pw, pd) in self.placed:
                if pd == "down":
                    if pc == c:
                        p_start = pr
                        p_end = pr + len(pw) - 1
                        my_start = r
                        my_end = r + len(word) - 1
                        if not (my_end < p_start - 1 or my_start > p_end + 1):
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
        self.placed_cells.add((r, c, word, direction))

    def unplace(self, word: str, r: int, c: int, direction: str):
        if direction == "across":
            for i in range(len(word)):
                if not self._cell_used_by_other(r, c + i, word, direction):
                    self.grid[r][c + i] = " "
        else:
            for i in range(len(word)):
                if not self._cell_used_by_other(r + i, c, word, direction):
                    self.grid[r + i][c] = " "
        self.placed = [p for p in self.placed if not (p[0] == r and p[1] == c and p[2] == word and p[3] == direction)]
        self.placed_cells.discard((r, c, word, direction))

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
        adj = defaultdict(set)
        for i, (r1, c1, w1, d1) in enumerate(self.placed):
            for j, (r2, c2, w2, d2) in enumerate(self.placed):
                if i >= j:
                    continue
                if self._share_cell(r1, c1, w1, d1, r2, c2, w2, d2):
                    adj[i].add(j)
                    adj[j].add(i)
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
        """Verify that all overlapping grid cells match between crossing entries."""
        cell_letters = {}
        for (r, c, w, d) in self.placed:
            if d == "across":
                for i, ch in enumerate(w):
                    cell = (r, c + i)
                    if cell in cell_letters and cell_letters[cell] != ch:
                        return False
                    cell_letters[cell] = ch
            else:
                for i, ch in enumerate(w):
                    cell = (r + i, c)
                    if cell in cell_letters and cell_letters[cell] != ch:
                        return False
                    cell_letters[cell] = ch
        return True

    def has_unintended_words(self) -> bool:
        """Detect any unbroken horizontal/vertical run of letters >= min_word_len
        that is NOT accounted for by exact placed grid entries."""
        # Build set of all cells occupied by valid placed entries
        valid_entry_cells = set()
        for (r, c, w, d) in self.placed:
            if d == "across":
                for i in range(len(w)):
                    valid_entry_cells.add((r, c + i))
            else:
                for i in range(len(w)):
                    valid_entry_cells.add((r + i, c))

        # Check horizontal runs
        for r in range(self.size):
            c = 0
            while c < self.size:
                if self.grid[r][c] != " ":
                    start = c
                    while c < self.size and self.grid[r][c] != " ":
                        c += 1
                    length = c - start
                    if length >= self.min_word_len:
                        run_cells = {(r, start + i) for i in range(length)}
                        # Check if this exact run corresponds to a placed 'across' entry
                        matched = any(
                            pd == "across" and pr == r and pc <= start and pc + len(pw) >= start + length
                            for (pr, pc, pw, pd) in self.placed
                        )
                        if not matched:
                            return True
                else:
                    c += 1

        # Check vertical runs
        for c in range(self.size):
            r = 0
            while r < self.size:
                if self.grid[r][c] != " ":
                    start = r
                    while r < self.size and self.grid[r][c] != " ":
                        r += 1
                    length = r - start
                    if length >= self.min_word_len:
                        matched = any(
                            pd == "down" and pc == c and pr <= start and pr + len(pw) >= start + length
                            for (pr, pc, pw, pd) in self.placed
                        )
                        if not matched:
                            return True
                else:
                    r += 1

        return False

    def solve(self, words: List[str], max_attempts: int = 100000) -> bool:
        """
        Attempt to place exactly `word_count` distinct words into the grid using backtracking
        with bounded `max_attempts`.
        """
        # Clean and filter words, ensuring uniqueness of candidate words
        cleaned_words = []
        seen = set()
        for w in words:
            norm = "".join(c for c in w.upper() if c.isalpha())
            if len(norm) >= self.min_word_len and norm not in seen:
                seen.add(norm)
                cleaned_words.append(norm)

        if len(cleaned_words) < self.word_count:
            return False

        words_sorted = sorted(cleaned_words, key=lambda w: -len(w))
        self.attempts = 0

        from itertools import combinations
        for combo in combinations(words_sorted, self.word_count):
            self.grid = [[" " for _ in range(self.size)] for _ in range(self.size)]
            self.placed = []
            self.placed_cells = set()
            if self._backtrack(list(combo), 0, max_attempts):
                return True
        return False

    def _backtrack(self, words: List[str], idx: int, max_attempts: int) -> bool:
        self.attempts += 1
        if self.attempts > max_attempts:
            return False

        if idx == len(words):
            return (
                len(self.placed) == self.word_count
                and self.is_connected()
                and self.all_intersections_valid()
                and not self.has_unintended_words()
            )

        word = words[idx]
        if any(w == word for (_, _, w, _) in self.placed):
            return self._backtrack(words, idx + 1, max_attempts)

        # If first word, place near center for better connectivity
        if len(self.placed) == 0:
            r = self.size // 2
            c = (self.size - len(word)) // 2
            for direction in ("across", "down"):
                if self.can_place(word, r, c, direction):
                    self.place(word, r, c, direction)
                    if self._backtrack(words, idx + 1, max_attempts):
                        return True
                    self.unplace(word, r, c, direction)
            return False

        # Try placing subsequent words
        for r in range(self.size):
            for c in range(self.size):
                for direction in ("across", "down"):
                    if self.can_place(word, r, c, direction):
                        self.place(word, r, c, direction)
                        if self._backtrack(words, idx + 1, max_attempts):
                            return True
                        self.unplace(word, r, c, direction)
        return False

    def get_entries(self) -> List[dict]:
        return [
            {"row": r, "col": c, "word": w, "direction": d}
            for (r, c, w, d) in self.placed
        ]
