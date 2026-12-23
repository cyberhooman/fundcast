"""20 other settings of the regression's open code: days to learn from x how hard it is pulled to its start.
   python research/settings.py recent 0|1    each run does half of them"""
import sys
sys.path.insert(0, "research")
from model_lab import *
name, part = sys.argv[1], int(sys.argv[2]); T = period(name); B = ["F0", "C30", "m1", "m8", "m24", "m72", "m168", "base"]; X = inputs(B).astype(np.float64); pr = np.array([.5, .5] + [0] * 6)
combos = [(d, p) for d in (20, 30, 45, 75, 90) for p in (.001, .05, .2, 1.0)][part::2]
out = np.array([fit_predict(X, T, days=d, pull=p, prior=pr)[:, T].transpose(1, 0, 2).reshape(len(T), 50) for d, p in combos]) * 100
np.save(f"data/set_{name}_{part}.npy", out.astype(np.float32)); print(name, part, combos)
if part == 0:
    st = fit_predict(X, T, pull=.01, prior=pr); np.save(f"data/stack_{name}.npy", st)
    np.save(f"data/spread_{name}.npy", (C[30][:, T].transpose(1, 0, 2).reshape(len(T), 50) * 100).round().astype(np.float32))
