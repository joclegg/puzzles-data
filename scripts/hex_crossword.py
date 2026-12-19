"""Generator for hex crosswords: a hexagon of hexagonal cells, words in three directions.

Cells use axial coordinates (q, r) with |q|, |r| and |q + r| at most the radius.
Rows are horizontal (pointy-top hexes), and words read in three directions:
across (q + 1), down-right (r + 1) and down-left (q - 1, r + 1).

Hex grids are too tightly linked to fill solid, so grids are free-form: a long
word goes through the middle, then words are added one at a time, each crossing
a letter already placed, as long as every run of two or more letters in any
direction is a placed word. Only words with a clue in crossword/clues.txt are
used, so hex grids need no new clues.

Usage: python3 scripts/hex_crossword.py RADIUS COUNT [--seed N] [--out PATH]
Appends COUNT new grids to PATH (default crossword/hex-<name>.txt). Each line
is `hRADIUS;solution`: the solution row by row from the top, each row left to
right, `#` for an empty cell. Row r (from -RADIUS to RADIUS) holds the cells
with q from max(-RADIUS, -RADIUS - r) to min(RADIUS, RADIUS - r).
"""
import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crossword import EXCLUDED_PATH, MIN_WORD, ROOT, Lexicon, load_clues  # noqa: E402

NAMES = {4: "small", 5: "medium", 6: "large"}
TARGET = {4: 11, 5: 15, 6: 21}
DIRECTIONS = ((1, 0), (0, 1), (-1, 1))


def cells(radius):
    """The board's cells, row by row, in the order a line stores them."""
    return [(q, r) for r in range(-radius, radius + 1)
            for q in range(max(-radius, -radius - r), min(radius, radius - r) + 1)]


def slots(radius, blocks):
    """The words: every run of MIN_WORD or more letters, in each of the three directions.

    Shorter runs are not words: where two words cross, letters touch in the third direction."""
    board = set(cells(radius))
    runs = []
    for dq, dr in DIRECTIONS:
        for cell in cells(radius):
            before = (cell[0] - dq, cell[1] - dr)
            if cell in blocks or (before in board and before not in blocks):
                continue
            run = [cell]
            while True:
                nxt = (run[-1][0] + dq, run[-1][1] + dr)
                if nxt not in board or nxt in blocks:
                    break
                run.append(nxt)
            if len(run) >= MIN_WORD:
                runs.append(run)
    return runs


def place(letters, word, start, direction):
    """The letters with word added, or None if it clashes or makes a stray run."""
    dq, dr = direction
    new = dict(letters)
    crossed = 0
    for i, ch in enumerate(word):
        cell = (start[0] + i * dq, start[1] + i * dr)
        have = new.get(cell)
        if have == ch:
            crossed += 1
        elif have is not None:
            return None
        new[cell] = ch
    if letters and not crossed or crossed == len(word):
        return None
    return new


def lines(radius):
    """Every full line of the board, in each direction, as a list of cells."""
    board = set(cells(radius))
    found = []
    for dq, dr in DIRECTIONS:
        for cell in cells(radius):
            if (cell[0] - dq, cell[1] - dr) in board:
                continue
            line = [cell]
            while (line[-1][0] + dq, line[-1][1] + dr) in board:
                line.append((line[-1][0] + dq, line[-1][1] + dr))
            found.append(line)
    return found


def segments(radius, letters):
    """Places a new word could go: runs of cells crossing a letter, ends clear."""
    found = []
    for line in lines(radius):
        n = len(line)
        for i in range(n):
            if i > 0 and line[i - 1] in letters:
                continue
            for j in range(i + MIN_WORD, n + 1):
                if j < n and line[j] in letters:
                    continue
                run = line[i:j]
                have = sum(c in letters for c in run)
                if 0 < have < len(run):
                    found.append(run)
    return found


def build(radius, lex, rng, target):
    """A free-form grid: {cell: letter} and its answers, or None."""
    board = set(cells(radius))
    size = max(n for n in lex.words if n <= 2 * radius + 1)
    first = rng.choice(lex.words[size])
    direction = rng.choice(DIRECTIONS)
    offset = (2 * radius + 1 - size) // 2 - radius
    letters = place({}, first, (offset * direction[0], offset * direction[1]),
                    direction)
    placed = {first}
    while len(placed) < target:
        options = segments(radius, letters)
        rng.shuffle(options)
        for run in options:
            n = len(run)
            mask = lex.full.get(n, 0)
            for i, cell in enumerate(run):
                if cell in letters:
                    mask &= lex.masks.get((n, i, letters[cell]), 0)
            if not mask:
                continue
            bits = []
            while mask and len(bits) < 200:
                low = mask & -mask
                bits.append(low)
                mask ^= low
            rng.shuffle(bits)
            for bit in bits[:20]:
                word = lex.words[n][bit.bit_length() - 1]
                if word in placed:
                    continue
                new = dict(letters)
                new.update(zip(run, word))
                runs = ["".join(new[c] for c in r)
                        for r in slots(radius, board - set(new))]
                if sorted(runs) == sorted(placed | {word}):
                    letters = new
                    placed.add(word)
                    break
            else:
                continue
            break
        else:
            return None
    return letters, placed


def answers(line):
    """The answers in a `hRADIUS;solution` line."""
    head, solution = line.split(";")
    radius = int(head[1:])
    board = cells(radius)
    letters = dict(zip(board, solution))
    blocks = {c for c, ch in letters.items() if ch == "#"}
    return ["".join(letters[c] for c in run) for run in slots(radius, blocks)]


def clashes(line, clues):
    words = answers(line)
    if any(w not in clues for w in words):
        return True
    seen = [clues[w].lower() for w in words]
    if len(seen) != len(set(seen)):
        return True
    lowered = {w.lower() for w in words}
    return any(clue in lowered for clue in seen)


def generate(radius, rng, lex, clues):
    board = cells(radius)
    while True:
        built = build(radius, lex, rng, TARGET[radius])
        if built is None:
            continue
        letters, _ = built
        line = f"h{radius};" + "".join(letters.get(c, "#") for c in board)
        if not clashes(line, clues):
            return line


def lexicon(clues, longest, uses, cap):
    return Lexicon(w for w in clues if w.isalpha()
                   and MIN_WORD <= len(w) <= longest and uses.get(w, 0) < cap)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("radius", type=int, choices=sorted(NAMES))
    parser.add_argument("count", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--max-uses", type=int,
                        help="most grids one word may appear in (default: 2%% "
                        "of COUNT, at least 5)")
    args = parser.parse_args()

    out = args.out or ROOT / "crossword" / f"hex-{NAMES[args.radius]}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    existing = set(out.read_text().splitlines()) if out.exists() else set()
    rng = random.Random(args.seed)
    excluded = set(EXCLUDED_PATH.read_text().split())
    clues = {w: c for w, c in load_clues().items() if w not in excluded}
    cap = args.max_uses or max(5, args.count // 50)
    uses = {}
    for line in existing:
        for word in answers(line):
            uses[word] = uses.get(word, 0) + 1
    longest = 2 * args.radius + 1

    added = 0
    with out.open("a") as f:
        while added < args.count:
            if added % 10 == 0:
                lex = lexicon(clues, longest, uses, cap)
            line = generate(args.radius, rng, lex, clues)
            if line in existing:
                continue
            existing.add(line)
            for word in answers(line):
                uses[word] = uses.get(word, 0) + 1
            f.write(line + "\n")
            f.flush()
            added += 1
            if added % 25 == 0:
                print(f"{out}: {added}/{args.count}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
