"""Orchestrator. Runs every source best-effort, writes snapshots/<date>/scan.json and latest/scan.json.

The output is everything the dashboard's data block needs EXCEPT the parts that need judgement or the
previous page state (nar tags, HISTORY/REJECTS/NARHIST/HOLDHIST advancement, carry-forward decisions).
Those stay with the cloud scan, which reads latest/scan.json and latest/status.json.
Exit code is always 0 when a file was written — a partial snapshot with an honest status beats no snapshot.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from datetime import timezone

from . import chains, discover, candles, safety, reprice
from .common import Http, Status, now_utc, now_sgt_str, drop_none, dump_json, SGT, log

CHAIN_GATE = {"dr": 1.3, "dv": 5}

# Time limits, in minutes from the start of the fetch (normal runs finish the whole fetch in 45-90 min).
# Each stage stops making calls at its limit and keeps what it has, so a slow day still writes a snapshot
# instead of being killed by GitHub with nothing saved (what happened on 1 Oct). The workflow's own job
# limit is 170 min; the build and page check after the fetch take about 5-10 min.
RUN_BUDGET_MIN = 135          # hard end of all network calls (re-pricing the track record runs last, up to here)
STAGE_END_MIN = {"chains": 25, "discovery": 60, "candles": 100, "safety": 120}


def stage(http: Http, name: str) -> None:
    http.stage_end = http.t0 + STAGE_END_MIN[name] * 60 if name in STAGE_END_MIN else None
    log.info("stage %s starts at %.0f min", name, http.elapsed_min())


def passing_chains(rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        dv = r.get("dv") or 0
        if dv >= CHAIN_GATE["dv"] and ((r.get("dr") or 0) >= CHAIN_GATE["dr"] or (r.get("dr30") or 0) >= CHAIN_GATE["dr"]):
            out.append(r["s"])
    return out


INFLOW_EXTRA = 3   # owner, 29 Oct 2026: also scan the 3 chains with the biggest 7-day net bridge inflow


def top_inflow_chains(inflow7: dict, core: list[str], n: int = INFLOW_EXTRA) -> list[str]:
    """The n chains with the biggest positive 7-day net bridge inflow, leaving out the core chains (scanned anyway)
    and chains with no token data source (e.g. Arc) — those are skipped and the next chain is taken instead."""
    picked: list[str] = []
    for s, v in sorted((inflow7 or {}).items(), key=lambda kv: -kv[1]):
        if v <= 0 or len(picked) == n:
            break
        if s in core or not discover.LLAMA_TO_DS.get(s):
            continue
        picked.append(s)
    return picked


EARLY_CHAINS = ["solana", "base", "bsc", "hyperliquid", "hyperevm", "robinhood", "elysium"]   # the core chains' DexScreener ids
WATCH_DAYS = 7


def breakout_watch(repo_root: str) -> dict:
    """Pairs seen in the $200k-$2m bands (m or e) in the last 7 days of snapshots: {chainId: {pair: token}}.
    If one of them is now above $2m it is a Breakout candidate (owner, 11 Nov 2026)."""
    import glob
    from datetime import timedelta
    cutoff = (now_utc() - timedelta(days=WATCH_DAYS)).astimezone(SGT).strftime("%Y-%m-%d")
    out: dict[str, dict] = {}
    for path in sorted(glob.glob(os.path.join(repo_root, "snapshots", "*", "scan.json"))):
        if os.path.basename(os.path.dirname(path))[:10] < cutoff:
            continue
        try:
            import json
            snap = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for t in snap.get("TOKENS") or []:
            if t.get("band") in ("m", "e", "b") and t.get("c") and t.get("pa"):
                out.setdefault(t["c"], {})[t["pa"]] = (t.get("ta") or "").lower()
    return out


def clean_token(t: dict) -> dict:
    t = {k: v for k, v in t.items() if not k.startswith("_")}
    order = ["c", "pa", "sym", "nm", "ta", "q", "dex", "mc", "liq", "lp", "v24", "v6", "v1", "b6", "s6", "ub", "us", "ubr", "tpw",
             "turn", "c1", "c6", "c24", "age", "tw", "web", "bo", "band", "ws", "px", "run", "retr", "vvp", "nd", "cs", "noCd",
             "sec", "rcs", "lpk", "t10", "hld", "stx", "sstx", "mint", "frz", "tb", "t1", "pool", "cN", "ver", "own", "cnm",
             "honey", "hpOk", "hpInc", "rk", "ran", "par", "wsh"]
    out = {k: t[k] for k in order if k in t and t[k] is not None}
    for k, v in t.items():
        if k not in out and v is not None:
            out[k] = v
    return out


def main(repo_root: str) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname).1s %(message)s", stream=sys.stdout)
    t0 = time.time()
    st = Status()
    http = Http(budget_s=RUN_BUDGET_MIN * 60)
    stamp = now_sgt_str()
    day = now_utc().astimezone(SGT).strftime("%Y-%m-%d")
    # the evening run saves to snapshots/<day>-pm/ so the morning snapshot is kept; "<day>-pm" sorts between
    # <day> and the next day, so every date comparison downstream still works. Scheduled runs say which one they
    # are (SCAN_SLOT, set by the workflow from the cron line); manual runs go by the clock (before 3pm = morning).
    slot = os.environ.get("SCAN_SLOT", "").strip() or ("am" if now_utc().astimezone(SGT).hour < 15 else "pm")
    snap_dir = day if slot == "am" else day + "-pm"

    # STEP 1 — chains
    stage(http, "chains")
    try:
        ch = chains.run(http, st)
    except Exception as e:  # noqa: BLE001
        st.fail("llama.chain_rows", f"chains stage crashed: {e}")
        ch = {"LAST_DAY": None, "DATA": [], "NETFLOW": None, "BRIDGES": None, "MAJORS": None, "perp_slugs_present": []}
    passing = passing_chains(ch["DATA"])
    log.info("passing chains: %s", passing)
    core = chains.CORE_CHAINS + chains.TOKEN_ONLY_CORE
    inflow = top_inflow_chains(ch.get("INFLOW7"), core)
    log.info("top 7-day inflow chains: %s", inflow)

    # STEP 2 — discovery + pair rows
    stage(http, "discovery")
    try:
        disc = discover.run(http, st, passing + [s for s in inflow if s not in passing], core,
                            watch=breakout_watch(repo_root), early_chains=EARLY_CHAINS)
    except Exception as e:  # noqa: BLE001
        st.fail("discovery", f"discovery stage crashed: {e}")
        disc = {"tokens": [], "chains_scanned": [], "NO_DEXSCREENER": []}
    tokens = disc["tokens"]
    log.info("tokens after narrowing: %d (%s)", len(tokens),
             " / ".join(f"{sum(t['band'] == b for t in tokens)} {b}" for b in ("m", "b", "e", "l")))

    # STEP 3 — candles/wallets, then safety
    if tokens:
        stage(http, "candles")
        try:
            candles.run(http, st, tokens)
        except Exception as e:  # noqa: BLE001
            st.fail("geckoterminal", f"candles stage crashed: {e}")
        stage(http, "safety")
        try:
            safety.run(http, st, tokens)
        except Exception as e:  # noqa: BLE001
            st.fail("safety", f"safety stage crashed: {e}")
        try:
            safety.wallet_checks(http, st, tokens)       # facts for the warning tags only (25 Dec 2026)
        except Exception as e:  # noqa: BLE001
            st.partial("wallet_tags", f"crashed: {e}")

    # STEP 4b support — re-price the track record's pairs
    stage(http, "reprice")
    try:
        prices = reprice.run(http, st, repo_root, tokens)
    except Exception as e:  # noqa: BLE001
        st.fail("reprice", f"reprice stage crashed: {e}")
        prices = {}

    status = st.as_dict()
    status["http_calls"] = dict(http.calls)
    status["rate_limited_429"] = dict(http.n429)
    status["fetch_minutes"] = round(http.elapsed_min(), 1)
    status["passing_chains"] = passing
    status["chains_scanned"] = disc.get("chains_scanned", [])
    status["inflow_chains"] = inflow
    scanned_ds = set(disc.get("chains_scanned", []))
    # DefiLlama names of the chains actually searched (core + hot + top inflow), for the page's "scanned" tags
    scanned_llama = [s for s in dict.fromkeys(core + passing + inflow)
                     if any(d in scanned_ds for d in discover.LLAMA_TO_DS.get(s, []))]
    out = {
        "schema": 1,
        "generated_at_sgt": stamp,
        "day_sgt": day,
        "SLOT": slot,
        "status": status["sources"],
        "LAST_DAY": ch.get("LAST_DAY"),
        "CORE_CHAINS": core,
        "NO_DEXSCREENER": [s for s in disc.get("NO_DEXSCREENER", []) if s in passing],
        "passing_chains": passing,
        "INFLOW_CHAINS": inflow,
        "SCANNED_CHAINS": scanned_llama,
        "DATA": ch["DATA"],
        "NETFLOW": ch.get("NETFLOW"),
        "BRIDGES": ch.get("BRIDGES"),
        "MAJORS": ch.get("MAJORS"),
        "perp_slugs_present": ch.get("perp_slugs_present", []),
        "TOKENS": [clean_token(t) for t in tokens],
        "PRICES": prices,
        "PRICES_CHECKED": 1,      # zeros and sudden jumps were confirmed with a second source (25 Dec 2026)
    }
    dump_json(os.path.join(repo_root, "snapshots", snap_dir, "scan.json"), out)
    dump_json(os.path.join(repo_root, "latest", "scan.json"), out)
    dump_json(os.path.join(repo_root, "latest", "status.json"), status)
    dump_json(os.path.join(repo_root, "snapshots", snap_dir, "status.json"), status)
    log.info("wrote snapshot for %s in %ds — %d chains, %d tokens, %d prices", day, int(time.time() - t0),
             len(out["DATA"]), len(out["TOKENS"]), len(prices))
    bad = [k for k, v in status["sources"].items() if v.get("state") == "fail"]
    if bad:
        log.warning("sources that FAILED this run: %s", bad)
    return 0


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    sys.exit(main(root))
