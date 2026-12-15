"""Offline check of the validator's rules on made-up funding. Run: python test_scoring.py"""
from fundcast import COINS, encode
from validator import score_window

H = 1000
prints = {c: {h: 1e-5 if h <= H + 1 else 1.4e-5 for h in range(H - 30, H + 30)} for c in COINS}  # funding jumps after the window
good = {c: [1.0e-5, 1.2e-5, 1.3e-5, 1.4e-5, 1.6e-5] for c in COINS}
older = {c: [0.9e-5, 1.1e-5, 1.25e-5, 1.4e-5, 1.5e-5] for c in COINS}
free = {c: [1.3e-5] * 5 for c in COINS}  # a single number, no range
st = {"forecasts": {
    "honest": {str(H - 1): encode(H - 1, older), str(H): encode(H, good)},
    "copier": {str(H): encode(H, older)},           # honest's forecast from the hour before
    "sybil1": {str(H): encode(H, free)},
    "sybil2": {str(H): encode(H, free)},
}, "skills": {}, "notes": {}}
miners = ["honest", "copier", "sybil1", "sybil2", "idle"]
score_window(H, miners, st, prints)
s = {hk: st["skills"][hk][str(H)] for hk in miners}
n = {hk: st["notes"][hk][str(H)] for hk in miners}
assert s["honest"] > 0 and "shared" not in n["honest"], n
assert s["copier"] == 0 and n["copier"] == "copy of a public forecast", n
assert s["sybil1"] == s["sybil2"] and "shared 2 ways" in n["sybil1"], n
assert s["idle"] == 0 and n["idle"] == "no forecast", n
print("ok", n)
