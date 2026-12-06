"""Appends Chess puzzles from the Lichess puzzle export to chess/<level>.txt.

Download https://database.lichess.org/lichess_db_puzzle.csv.zst, decompress it
with `zstd -d`, then run for example:

    python3 scripts/chess.py lichess_db_puzzle.csv --mates 80 --others 120

Each level takes the puzzles in its rating band that are popular, often played
and settled in rating, skipping any puzzle id or starting position already in
the bank, in puzzle id order. Every app replays each line through its own move
generator in its tests, so check a new bank by running them.
"""
import argparse
import csv
import sys
from pathlib import Path

LEVELS = (
    ("beginner", 0, 1000),
    ("easy", 1000, 1400),
    ("medium", 1400, 1800),
    ("hard", 1800, 2200),
    ("expert", 2200, 10000),
)
MIN_POPULARITY = 75
MIN_PLAYS = 20
MAX_DEVIATION = 100


def start_key(fen, moves):
    return " ".join(fen.split()[:4]) + " " + moves.split()[0]


def read_bank(path):
    ids, starts = set(), set()
    if path.exists():
        for line in path.read_text().splitlines():
            if line:
                puzzle_id, fen, moves = line.split("|")[:3]
                ids.add(puzzle_id)
                starts.add(start_key(fen, moves))
    return ids, starts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--mates", type=int, required=True)
    parser.add_argument("--others", type=int, required=True)
    args = parser.parse_args()

    banks = {}
    for level, _, _ in LEVELS:
        path = Path("chess") / f"{level}.txt"
        ids, starts = read_bank(path)
        banks[level] = {"path": path, "ids": ids, "starts": starts, "mates": [], "others": []}

    with args.csv.open(newline="") as handle:
        rows = sorted(csv.DictReader(handle), key=lambda row: row["PuzzleId"])
    for row in rows:
        if (
            int(row["Popularity"]) < MIN_POPULARITY
            or int(row["NbPlays"]) < MIN_PLAYS
            or int(row["RatingDeviation"]) > MAX_DEVIATION
        ):
            continue
        rating = int(row["Rating"])
        level = next(name for name, low, high in LEVELS if low <= rating < high)
        bank = banks[level]
        start = start_key(row["FEN"], row["Moves"])
        if row["PuzzleId"] in bank["ids"] or start in bank["starts"]:
            continue
        themes = row["Themes"].split()
        kind = "mates" if "mate" in themes else "others"
        wanted = args.mates if kind == "mates" else args.others
        if len(bank[kind]) >= wanted:
            continue
        bank["ids"].add(row["PuzzleId"])
        bank["starts"].add(start)
        bank[kind].append(
            "|".join((row["PuzzleId"], row["FEN"], row["Moves"], row["Rating"], row["Themes"], row["GameUrl"]))
        )

    for level, bank in banks.items():
        lines = bank["mates"] + bank["others"]
        with bank["path"].open("a") as handle:
            handle.writelines(line + "\n" for line in lines)
        print(f"{bank['path']}: appended {len(lines)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
