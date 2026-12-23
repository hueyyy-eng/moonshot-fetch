"""TEMP read-only probe: which holder / wallet facts do our free sources give? Removed after the run."""
import json, time, collections, requests
S = requests.Session(); S.headers["User-Agent"] = "moonshot-scanner/1.0"
def get(u, **p):
    for i in range(3):
        r = S.get(u, params=p or None, timeout=25)
        if r.status_code == 429: time.sleep(20 + 15 * i); continue
        return r.status_code, (r.json() if r.status_code == 200 else r.text[:120])
    return 429, None
T = json.load(open("latest/scan.json"))["TOKENS"]
sol = [t for t in T if t["c"] == "solana" and t.get("band") in ("m", "e", "b")][:12]
print("== RUGCHECK full report")
for i, t in enumerate(sol):
    c, j = get(f"https://api.rugcheck.xyz/v1/tokens/{t['ta']}/report"); time.sleep(2)
    if c != 200: print(t["sym"], c, j); continue
    if i == 0: print("keys", sorted(j))
    th = j.get("topHolders") or []; ct = j.get("creatorTokens") or []
    nets = j.get("insiderNetworks") or []
    print(t["sym"], "| creator", bool(j.get("creator")), "creatorTokens", len(ct), (ct[0] if ct else None), "| creatorBal", j.get("creatorBalance"),
          "| holders", j.get("totalHolders"), "topH", len(th), "insiderTop", sum(bool(h.get("insider")) for h in th),
          "| graphInsiders", j.get("graphInsidersDetected"), "nets", len(nets), {k: v for k, v in (nets[0] if nets else {}).items() if k not in ("id",)},
          "| launchpad", (j.get("launchpad") or {}).get("name") if isinstance(j.get("launchpad"), dict) else j.get("launchpad"), "rugged", j.get("rugged"))
print("== GOPLUS")
for t in [t for t in T if t["c"] in ("bsc", "base", "ethereum") and t.get("band") in ("m", "e", "b")][:8]:
    c, j = get(f"https://api.gopluslabs.io/api/v1/token_security/{ {'bsc':56,'base':8453,'ethereum':1}[t['c']] }", contract_addresses=t["ta"]); time.sleep(3)
    d = next(iter(((j or {}).get("result") or {}).values()), None) if c == 200 else None
    print(t["c"], t["sym"], None if not d else {k: d.get(k) for k in ("creator_address", "creator_percent", "owner_percent", "honeypot_with_same_creator", "holder_count")})
print("== GECKOTERMINAL trades")
G = "https://api.geckoterminal.com/api/v2/networks"; N = {"solana": "solana", "bsc": "bsc", "base": "base", "robinhood": "robinhood", "ethereum": "eth", "elysium": "elysium"}
pick = []
for ch in N: pick += [t for t in T if t["c"] == ch and t.get("band") in ("m", "e", "b")][:3]
for t in pick:
    c, j = get(f"{G}/{N[t['c']]}/pools/{t['pa']}/trades"); time.sleep(5)
    if c != 200: print(t["c"], t["sym"], c, j); continue
    tr = [x["attributes"] for x in j.get("data", [])]
    if not tr: print(t["c"], t["sym"], "no trades"); continue
    w = collections.defaultdict(lambda: [0.0, 0.0])
    for x in tr: w[x.get("tx_from_address")][x["kind"] == "sell"] += float(x.get("volume_in_usd") or 0)
    tot = sum(a + b for a, b in w.values()) or 1; flip = sum(2 * min(a, b) for a, b in w.values()); top3 = sum(sorted((a + b for a, b in w.values()), reverse=True)[:3])
    print(t["c"], t["sym"], "trades", len(tr), "wallets", len(w), "span", tr[-1]["block_timestamp"], "->", tr[0]["block_timestamp"], "| $100+ buyers", sum(a >= 100 for a, b in w.values()),
          "| net $%d" % sum(a - b for a, b in w.values()), "| self-traded %.0f%%" % (100 * flip / tot), "| top3 wallets %.0f%%" % (100 * top3 / tot))
print("== FALSE ZEROS: five-list tokens now at 0, asked on GeckoTerminal")
Z = json.load(open("diag/zeros.json")); out = collections.Counter(); ex = []
by = collections.defaultdict(list)
for z in Z: by[z["c"]].append(z)
for ch, zs in by.items():
    net = {"ethereum": "eth", "arbitrum": "arbitrum", "optimism": "optimism"}.get(ch, ch)
    for i in range(0, len(zs), 30):
        b = zs[i:i + 30]; c, j = get(f"{G}/{net}/pools/multi/{','.join(z['pa'] for z in b)}"); time.sleep(5)
        if c != 200: out[f"{ch} http {c}"] += len(b); continue
        got = {x["attributes"]["address"].lower(): x["attributes"] for x in j.get("data", [])}
        for z in b:
            a = got.get(z["pa"].lower())
            if not a: out["not on GT either"] += 1; continue
            r = float(a.get("reserve_in_usd") or 0); p = float(a.get("base_token_price_usd") or 0)
            k = "alive (pool $1k+)" if r >= 1000 else "drained (pool under $1k)"; out[k] += 1
            ex.append((k[:5], z["l"], z["sym"], ch, "pool $%d" % r, "now/last %.2f" % (p / z["last"]) if z["last"] else "?", "now/listed %.2f" % (p / z["px"])))
print(dict(out)); [print(*e) for e in ex[:60]]
