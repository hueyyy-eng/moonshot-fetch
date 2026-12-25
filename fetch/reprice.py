"""STEP 4b support — re-price every pair the track record could be following.

The job cannot read the dashboard's HISTORY/REJECTS, so it re-prices the union of:
  - seed_pairs.json (the track record's pairs at the time this repo was set up)
  - every token in the last 60 days of committed snapshots
  - older pairs whose last reading is a zero nobody has confirmed yet
  - today's tokens (already priced — reused, not refetched)
Output: {"<chainId>:<pairAddress>": priceUsd}.

Since 25 Dec 2026 DexScreener is not believed on its own when it leaves a pair out, reports an (almost) empty pool,
quotes the other token of the pair, or shows a sudden jump: GeckoTerminal is asked for its price and pool size.
  0       = gone: the pool is empty, or neither source knows the pair
  absent  = could not be confirmed this time (the page keeps the last known price; asked again next scan)
"""
from __future__ import annotations

import glob
import os
from datetime import datetime, timedelta, timezone

from .common import Http, Status, load_json, log
from .discover import DS_API, DS_TO_GT, GT

MIN_POOL_USD = 1000.0      # a pool smaller than this cannot be sold into: the token counts as gone
JUMP = 5.0                 # a price above 5x the last known one is checked with the second source
IMPOSSIBLE = 50.0          # above 50x the last known price: never believed
MAX_GT_CALLS = 45          # second-source calls per scan (30 pairs each, ~10 min at most); the rest waits for the next scan


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _gt_answer(d: dict, ta: str | None):
    """(price of our token, pool size in USD) from one GeckoTerminal pool"""
    a = d.get("attributes") or {}
    side = "base"
    if ta:
        ids = {k: (((d.get("relationships") or {}).get(f"{k}_token") or {}).get("data") or {}).get("id") or ""
               for k in ("base", "quote")}
        if ids["quote"].lower().endswith(ta.lower()) and not ids["base"].lower().endswith(ta.lower()):
            side = "quote"
    return _num(a.get(f"{side}_token_price_usd")), _num(a.get("reserve_in_usd"))


def quotes(http, want: dict, last: dict, dead=frozenset(), max_gt: int = MAX_GT_CALLS):
    """want {chain: {pair: token address or None}}, last {"chain:pair" lower-case: last live price},
    dead = pairs already confirmed gone. Returns ({"chain:pair": price}, counts)."""
    out: dict[str, float] = {}
    ask: dict[str, list] = {}
    n = {"batches": 0, "failed": 0, "asked": 0, "gone": 0, "saved": 0, "jumps": 0, "unsure": 0}
    for chain, pas in want.items():
        todo = list(pas)
        for i in range(0, len(todo), 30):
            batch = todo[i:i + 30]
            n["batches"] += 1
            try:
                j = http.get(f"{DS_API}/latest/dex/pairs/{chain}/{','.join(batch)}", retries=2)
            except Exception as e:  # noqa: BLE001 - a failed batch is missing, never zero
                n["failed"] += 1
                log.warning("reprice %s batch: %s", chain, str(e)[:80])
                continue
            seen = {(p.get("pairAddress") or "").lower(): p for p in (j or {}).get("pairs") or []}
            for a in batch:
                k, p = f"{chain}:{a}", seen.get(a.lower())
                px = _num((p or {}).get("priceUsd"))
                if px is None:
                    if k.lower() in dead:
                        out[k] = 0.0
                    else:
                        ask.setdefault(chain, []).append((a, "missing"))
                    continue
                pool = _num((p.get("liquidity") or {}).get("usd"))
                base = ((p.get("baseToken") or {}).get("address") or "").lower()
                old = last.get(k.lower())
                if old and px > JUMP * old:
                    ask.setdefault(chain, []).append((a, "jump"))
                elif (pool is not None and pool < MIN_POOL_USD) or (pas[a] and base and base != pas[a].lower()):
                    ask.setdefault(chain, []).append((a, "pool"))
                else:
                    out[k] = px
    calls = 0
    for chain, items in ask.items():
        net = DS_TO_GT.get(chain)
        for i in range(0, len(items), 30):
            batch = items[i:i + 30]
            got = None
            if net and calls < max_gt and not http.out_of_time():
                calls += 1
                try:
                    j = http.get(f"{GT}/networks/{net}/pools/multi/{','.join(a for a, _ in batch)}", retries=2)
                    if isinstance((j or {}).get("data"), list):
                        got = {((d.get("attributes") or {}).get("address") or "").lower(): d for d in j["data"]}
                except Exception as e:  # noqa: BLE001
                    log.warning("reprice second source %s: %s", chain, str(e)[:80])
            for a, why in batch:
                k = f"{chain}:{a}"
                n["asked"] += 1
                if got is None:
                    n["unsure"] += 1
                    continue
                d = got.get(a.lower())
                px, pool = _gt_answer(d, want[chain][a]) if d else (None, None)
                old = last.get(k.lower())
                if (d is None and why == "missing") or (pool is not None and pool < MIN_POOL_USD):
                    out[k] = 0.0
                    n["gone"] += 1
                    n["jumps"] += int(why == "jump")
                elif not px or pool is None or (old and px > IMPOSSIBLE * old):
                    n["unsure"] += 1
                else:
                    out[k] = px
                    n["saved"] += int(why == "missing")
    return out, n


def collect_pairs(repo_root: str, todays: list[dict]):
    """({chain: {pair: token address}} newest first, last live price per pair, pairs confirmed gone)"""
    ta: dict[tuple, str | None] = {}
    recent: dict[tuple, str] = {}
    for p in load_json(os.path.join(repo_root, "seed_pairs.json"), default=[]):
        recent[(p["c"], p["pa"])] = ""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=60)).strftime("%Y-%m-%d")
    last: dict[str, float] = {}
    zero: dict[str, tuple] = {}                        # last reading was 0: (chain, pair, confirmed by a second source)
    order = lambda p: (lambda d: (d[:10], d.endswith("-pm")))(os.path.basename(os.path.dirname(p)))  # noqa: E731
    for path in sorted(glob.glob(os.path.join(repo_root, "snapshots", "*", "scan.json")), key=order):
        day = os.path.basename(os.path.dirname(path))
        snap = load_json(path, default={}) or {}
        checked = bool(snap.get("PRICES_CHECKED"))
        for k, v in (snap.get("PRICES") or {}).items():
            if v:
                last[k.lower()] = float(v)
                zero.pop(k.lower(), None)
            elif v is not None:
                c, pa = k.split(":", 1)
                zero[k.lower()] = (c, pa, checked)
        for t in snap.get("TOKENS") or []:
            if t.get("c") and t.get("pa"):
                ta[(t["c"], t["pa"])] = t.get("ta")
                if t.get("px"):
                    last[f"{t['c']}:{t['pa']}".lower()] = float(t["px"])
                if day >= cutoff:
                    recent[(t["c"], t["pa"])] = day
    for t in todays:
        recent[(t["c"], t["pa"])] = "9"
        ta[(t["c"], t["pa"])] = t.get("ta")
    for c, pa, checked in zero.values():
        if not checked:
            recent.setdefault((c, pa), "")
    pairs: dict[str, dict] = {}
    for (c, pa), _ in sorted(recent.items(), key=lambda x: x[1], reverse=True):
        pairs.setdefault(c, {})[pa] = ta.get((c, pa))
    return pairs, last, frozenset(k for k, z in zero.items() if z[2])


def run(http: Http, st: Status, repo_root: str, todays: list[dict]) -> dict[str, float]:
    http.pace("api.dexscreener.com", 200)
    prices: dict[str, float] = {f"{t['c']}:{t['pa']}": t.get("px") for t in todays if t.get("px") is not None}
    pairs, last, dead = collect_pairs(repo_root, todays)
    want = {c: {a: ta for a, ta in pas.items() if f"{c}:{a}" not in prices} for c, pas in pairs.items()}
    got, n = quotes(http, want, last, dead)
    prices.update(got)
    total = sum(len(v) for v in pairs.values())
    info = dict(pairs=total, priced=len(prices), second_source={k: n[k] for k in ("asked", "gone", "saved", "jumps", "unsure")})
    if n["failed"] and n["failed"] == n["batches"]:
        st.fail("reprice", f"all {n['batches']} batches failed", **info)
    elif n["failed"]:
        st.partial("reprice", f"{n['failed']}/{n['batches']} batches failed — missing pairs are absent, not zero", **info)
    else:
        st.ok("reprice", **info)
    return prices
