"""validator.open_seals against good, stolen, broken and unopenable seals, with a stand-in for the chain library."""
import sys, time, types
sys.path.insert(0, "fundcast")
class Boom(BaseException): pass  # the Rust side can raise things that are not an Exception
def decrypt(raw, key):
    if raw == "dead": raise Boom("bad bytes")
    return bytes.fromhex(raw)
tl = types.SimpleNamespace(_core=types.SimpleNamespace(decrypt_with_signature=decrypt), Timelocked=types.SimpleNamespace(parse=lambda raw: types.SimpleNamespace(ciphertext=raw)), round_at=lambda t: int(t))
sys.modules["bittensor"] = types.SimpleNamespace(timelock=tl)
import validator
asked = []
from fundcast import COINS, HOUR, encode, sign
A, B = "5" + "A" * 47, "5" + "B" * 47; now = int(time.time() // HOUR); fc = {c: [1e-6, 2e-6, 3e-6, 4e-6, 5e-6] for c in COINS}
x = lambda s: s.encode().hex() if isinstance(s, str) else s.hex()
def seal(raw, hours=1): return {"block": 1, "hours": hours, "sealed": raw}
h = now - 1; old = now - 5
st = {"sealed_from": 0, "forecasts": {}, "missed": {}, "seals": {
    "good": None, A: {str(h): seal(x(sign(encode(h, fc), A))), str(old): seal("dead"), str(h - 1): seal(x(sign(encode(h - 1, fc), A)))}, B: {str(h): seal(x(sign(encode(h, fc), A))), str(h - 2): seal(x(b"\xff\xfe")), str(h - 3): seal(x("AAAA|" + B[-16:])), str(now - 2): seal(x(sign(encode(now - 2, fc), B)), 26)}}}
del st["seals"]["good"]
validator.drand_key = lambda r: asked.append(r) or (None if r == h * HOUR else "key")  # no key yet for the seals of window h - 1
validator.open_seals(st)
assert list(st["forecasts"]) == [A] and st["forecasts"][A] == {str(h): encode(h, fc)}, st["forecasts"]
assert "sealed" in st["seals"][B][str(now - 2)], "a 26h seal must stay shut"
assert "sealed" in st["seals"][A][str(h - 1)], "no key from drand yet, keep the seal"
assert set(st["missed"][B]) == {str(h), str(h - 2), str(h - 3)}, st["missed"]
assert "cannot be opened" in st["missed"][A][str(old)] and "sealed" not in st["seals"][A][str(old)], "a broken seal must not hold up the pay"
print("ok", st["missed"])
