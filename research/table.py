"""The test table for the README and the page, from the result files of all_periods.sh:  python research/table.py TAG period ..."""
import re, sys
from pathlib import Path
tag, periods = sys.argv[1], sys.argv[2:]
NAME = {"fifth": "Mar to May 2025", "fourth": "Aug to Oct 2025", "third": "Jan to Mar 2026", "older": "May to Aug 2026", "recent": "Oct to Dec 2026"}
text = {p: "\n".join(f.read_text(encoding="utf8", errors="replace") for f in Path("data").glob(f"x_{tag}_{p}_*.txt")) for p in periods}
def pay(p, names):  # the most any of these took
    got = [re.search(re.escape(n) + r": attacker (-?\d+)%", text[p]) for n in names]; return f"{max(int(g[1]) for g in got)}%" if all(got) else "?"
def joins(p, n): g = re.search(rf"^{re.escape(n)} +in (\d+)/(\d+)", text[p], re.M); return f"{g[1]} of {g[2]}" if g else "?"
def feed(p, n="good only"): g = re.search(rf"^{n} +feed ([+-][\d.]+)", text[p], re.M); return f"{float(g[1]):.1%}" if g else "?"
def med(p): g = re.search(r"^good +in \S+ within 20 days, median (\d+)h", text[p], re.M); return f"{g[1]} hours" if g else "?"
rows = [("Copy the paid miner: as it is, 1 number moved, 2% higher, refreshed, or on 20 keys with noise", lambda p: pay(p, ["copy", "copy, one number moved 1%", "copy x1.02", "copy refreshed with public data", "20 copies with noise"])),
        ("Run its open code on 1 or 20 keys, or only in calm hours", lambda p: pay(p, ["good's code on 1 key", "good's code on 20 keys, noise 0.02", "same, noise 0.3 held 24h", "same, only calm hours"])),
        ("Run its open code with 20 range widths", lambda p: pay(p, ["same, 20 range widths"])),
        ("Run its open code with 20 other settings", lambda p: pay(p, ["same, 20 other settings"])),
        ("Send the free forecast, the 24 hour average, or 20 random versions", lambda p: pay(p, ["free forecast as it is", "24h average", "20 lottery keys on free"])),
        ("Send 20 blends of the 24 hour, 72 hour and 7 day averages", lambda p: pay(p, ["20 blends of 24h/72h/7d"])),
        ("Always answer 0, alone on an empty list: starts that got paid", lambda p: joins(p, "return 0")),
        ("My weak miner honest2, alone on an empty list: starts that got paid", lambda p: joins(p, "honest2")),
        ("My good model honest3: starts that got paid within 20 days", lambda p: joins(p, "good")),
        ("Its usual wait before the first pay", med), ("Error it takes away from the free forecast", feed)]
print("| Trick, and what it earned | " + " | ".join(NAME[p] for p in periods) + " |\n|---|" + "---:|" * len(periods))
for n, f in rows: print(f"| {n} | " + " | ".join(f(p) for p in periods) + " |")
