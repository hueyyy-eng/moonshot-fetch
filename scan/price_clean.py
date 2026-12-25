"""Clean price history (25 Dec 2026). Two kinds of bad readings sit in the snapshots written before that day:

  false zeros  - DexScreener leaves quiet pairs out of its answer; they were written down as 0 and often came back later
  false jumps  - a pool emptied by its creator quotes a frozen, absurd price (e.g. exactly 299x) nobody can sell at

Snapshots are never edited. Everything that measures results (page builder, pattern study, review study) reads prices
through here instead. Scans made since then carry PRICES_CHECKED: fetch/reprice.py asked a second source first.
"""
from __future__ import annotations

import json
import os

JUMP = 3.0         # a rise above 3x between two readings needs confirming
IMPOSSIBLE = 50.0  # a rise above 50x between two readings is never believed


def clean(points: list) -> list:
    """[(scan, price, trusted)] in time order -> [(scan, price)]: false zeros and unconfirmed jumps left out.
    A zero stays only when no believable price follows it (then the token is gone); it is kept once, at the end."""
    out, good, zero = [], [], None
    live = [(d, v, ok) for d, v, ok in points if v > 0]
    first_sure = next((v for _, v, ok in live if ok), None)
    after = {d: i for i, (d, _, _) in enumerate(live)}
    for d, v, trusted in points:
        if v <= 0:
            zero = zero or d
            continue
        ref = max(good[-3:]) if good else first_sure
        if ref and v > JUMP * ref:
            if v > IMPOSSIBLE * ref:
                continue
            if not trusted:                       # real prices keep moving; an emptied pool's price is frozen
                nxt = [x for _, x, _ in live[after[d] + 1:after[d] + 5]]
                moves = len(nxt) >= 2 and max(nxt + [v]) / min(nxt + [v]) > 1.005
                if not moves or sorted(nxt)[len(nxt) // 2] < v / 2:
                    continue
        good.append(v)
        out.append((d, v))
        zero = None
    if zero:
        out.append((zero, 0.0))
    return out


def snap_names(root: str) -> list:
    base = os.path.join(root, "snapshots")
    if not os.path.isdir(base):
        return []
    return sorted((d for d in os.listdir(base) if os.path.exists(os.path.join(base, d, "scan.json"))),
                  key=lambda d: (d[:10], d.endswith("-pm")))


def add_scan(raw: dict, d: str, scan: dict) -> None:
    """collect one scan's readings: raw[key][scan name] = (price, trusted)"""
    ok = bool(scan.get("PRICES_CHECKED"))
    for k, v in (scan.get("PRICES") or {}).items():
        if v is not None:
            raw.setdefault(k.lower(), {})[d] = (float(v), ok)
    for t in scan.get("TOKENS") or []:            # a token on the page passed the pool-size checks: trusted
        if t.get("pa") and t.get("px"):
            raw.setdefault(f"{t['c']}:{t['pa']}".lower(), {})[d] = (float(t["px"]), True)


def clean_all(raw: dict) -> dict:
    """{key: {scan name: price}}, cleaned"""
    order = lambda d: (d[:10], d.endswith("-pm"))  # noqa: E731
    return {k: dict(clean([(d, *by[d]) for d in sorted(by, key=order)])) for k, by in raw.items()}


def load_raw(root: str) -> tuple:
    names, raw = snap_names(root), {}
    for d in names:
        try:
            add_scan(raw, d, json.load(open(os.path.join(root, "snapshots", d, "scan.json"), encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return names, raw
