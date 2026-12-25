# CLAUDE.md — Moonshot Scanner rules

These are the owner's standing rules for this repo. Follow them in every session.
If a change would break one of them, stop and ask first.

## Security (most important)

- **This repo is PUBLIC.** Anyone on the internet can read every file and every commit.
- Never put an API key, password, token or private URL in any file, commit message,
  code comment, log line or test fixture — not even temporarily.
- Keys live only in **GitHub → Settings → Secrets and variables → Actions** and reach the
  code as environment variables (today: `BLOCKSCOUT_API_KEY`, read in `fetch/safety.py`,
  `GDRIVE_SERVICE_ACCOUNT_JSON` + `GDRIVE_FOLDER_ID`, read in `scan/upload_drive.py`, and
  `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`, read in `scan/telegram.py`).
- **GoPlus retries (21 Dec 2026):** GoPlus answers "too many requests" with HTTP 200 and its own error code, so
  `goplus()` in `fetch/safety.py` waits 15 s and asks once more; EVM tokens still without data get one second try at
  the end of the safety stage. Counts (`limited`, `second_try`, `recovered`) are in `latest/status.json`.
- If a new source needs a key, add it as an Actions secret and pass it in through `env:`
  in `.github/workflows/daily.yml`. Tell the owner the secret's name; never ask them to paste the value into chat.

## Schedule

- Two scans a day, a **morning** and an **evening** scan. Since 1 Nov 2026 (owner's request) they are
  scheduled at **2:53am SGT** and **12:37pm SGT** (cron `53 18 * * *` and `37 4 * * *` in UTC, in
  `.github/workflows/daily.yml`), because GitHub starts scheduled runs 5-6 hours late and a scan takes
  1.5-2 hours. Aim: morning page ready **~10-10:30am**, evening page **~8pm**.
- The morning scan **never fetches before 8:15am SGT** (00:15 UTC): CoinGecko/GeckoTerminal and DefiLlama close
  their daily figures at 8am SGT, and the scanner only uses closed days. If GitHub starts it early, the `wait` job
  in the workflow waits until then (owner's choice, 2 Nov 2026). Keep this.
- Each run knows which scan it is from its cron line (`SCAN_SLOT` → `SLOT` in `latest/scan.json`, `slot` in
  `site/summary.json`): morning → `snapshots/<day>/`, evening → `snapshots/<day>-pm/`. Manual runs: before 3pm SGT = morning.
  If a cron line changes, change the matching `SCAN_SLOT` line in the workflow too.
- Do not change these times without being asked.

## Quick Solana + BSC check + Telegram alerts (owner, 9 Nov 2026; BSC added 11 Nov 2026)

- `.github/workflows/quick.yml` runs `fetch/quick.py` every 2 hours from 7:23am to 9:23pm SGT.
- **Self-restarting chain (owner, 13 Nov 2026):** GitHub dropped most timed starts (12 Nov: 2 of 8), so after each
  check the `next` job waits until the next slot (`scan/quick_next.py`: next 7:23 / 9:23 ... 9:23pm SGT slot at least
  30 min away) and presses the workflow's own "Run workflow" button with the built-in GitHub token (`actions: write`,
  no extra secret). Overnight one `relay` run only waits (a job may run 6 hours at most). The cron line stays as a
  backup that restarts a broken chain; concurrency group `quick-chain` keeps only the newest chain waiting.
  The "Start the next quick check" step tries up to 4 times (21 Dec 2026: one failed press on 23 Nov broke the chain ~6 h).
  Solana and BSC, same code as the daily scan, then the dashboard's own rules from `scan/build_block.py`. Only the
  $500k–$2m band can be alerted.
- It sends a Telegram message (`scan/telegram.py`) for each token that would be on **Igniting or Momentum** (Runners
  removed 25 Dec 2026)
  AND scores **60+**, is not already on the dashboard's lists and was not alerted in the last 3 days (remembered in
  `.alerts/sent.json` through the workflow cache, never committed). At most 5 alerts per check.
- **Quiet 11pm–7am SGT:** a run that lands in those hours sends nothing. Never put a sell target in an alert
  (no per-token 2x target, see Tracking). The quick check never changes the dashboard.
- The token is never printed: error messages are cleaned of it before they reach the public log.
- **Micro watch (silent experiment, 11 Nov 2026):** the quick check also writes down every **Solana** token it first
  sees at **$50k–$200k with a pool of $10k+** ("micro") and at $200k–$500k ("early", for comparison), then re-prices
  them at every check. **No list, no Telegram alert.** Log: `.alerts/watch.json` (cache), copied by the daily scan to
  `site/micro-watch.json` (bot-written) and shown in the Review tab by size tier. Judged at the **22 Nov and 6 Dec 2026**
  reviews before it may feed any list or alert.
- **List watch (silent measurement, 21 Dec 2026):** the quick check also follows every token on the published page's
  Shortlist and Igniting lists with a 2-hourly price series for its first 7 days (`update_list_watch` in
  `fetch/quick.py`; baseline = the first price the check sees). No list, no alert, no page change. Log:
  `.alerts/listwatch.json` (cache), copied to `site/list-watch.json` by the daily scan. Purpose: after ~2 weeks,
  re-test the exit rules at 2-hour speed (the 21 Dec review found no profitable exit at twice-a-day speed).

## Google Drive copy

- After **every** scan (morning, evening and manual "Run workflow" runs), the last step of
  `.github/workflows/daily.yml` runs `scan/upload_drive.py`. It copies these six files from `site/` to the
  owner's Drive folder **"Claude Projects/Moonshot Scanner"**, overwriting the files already there (same names):
  `track-record.csv`, `price-tracking.csv`, `daily-lists.csv`, `near-miss-log.csv`, `narrative-log.csv`, `holder-log.csv`.
- It signs in as a Google **service account** (a robot login) that has Editor access to that one folder only.
  Secrets: `GDRIVE_SERVICE_ACCOUNT_JSON` (the key file) and `GDRIVE_FOLDER_ID`. Never write the folder ID,
  file IDs or Drive links into the repo or print them in the logs.
- The robot can only **replace** files, not create them (Google's rule for personal Gmail Drives).
  If a file is deleted from Drive, the owner uploads one copy by hand once.
- If any file is not copied, the step **fails the run (red)** so the owner gets GitHub's failure email.
  The page is already published by then. Keep it that way.
- The owner's Claude scheduled task also uploads these files today. The owner will remove that step
  themselves after a few days. Do not edit that scheduled task.

## Playbook: three pots

| Pot | Name | Who goes in it |
|---|---|---|
| A | **Leader of the Leaders** | Survived a drawdown and still trades. Safest. |
| B | **Emerging Leaders** | Past the launch window, not yet proven through a cycle. |
| C | **Itch Hand Early Plays** | Very new, no history, or already ran. **Easy mode only.** |

- Pot percentages always **add up to 100%**.
- The **biggest share goes to the safest pot** (A ≥ B ≥ C). No fixed numbers — this rule only.
- Pot C is used **only in Easy mode**. In Mixed and Hard mode, C gets 0%.
- Every token shows **one line beside it saying why it is in its pot**.
- Tokens are listed **per chain AND grouped by narrative** (both views must exist).

## Discovery

- Keep the **separate higher-cap discovery pass** (the "leader" band, market cap ≥ $2m)
  that feeds pot A. Do not merge it into the $500k–$2m moonshot pass or remove it.
- Tokens are searched on: the 6 **core** chains (Solana, Base, BSC, Hyperliquid, Robinhood Chain, **Elysium**), every
  **hot** chain, and the **3 chains with the biggest 7-day net bridge inflow** that are not core
  (`top_inflow_chains` in `fetch/main.py`, picked fresh every scan). A chain with no token data source
  (e.g. Arc) is skipped and the next one taken. These show a **"top inflow"** tag on the page.
- **Elysium** (added 8 Nov 2026, owner's request) is the new HYPE-paired chain GeckoTerminal and DexScreener call
  `elysium` — not Vulcan Forged's older "Elysium" (PYR), which is what DefiLlama tracks under that name. So it is
  token-search only (`TOKEN_ONLY_CORE` in `fetch/chains.py`): no DefiLlama chain row, never "hot" or "top inflow".
- **No rug check on Elysium:** GoPlus and Honeypot.is do not cover it yet. By the owner's choice its tokens may still
  reach Shortlist, Pullback, Igniting and Momentum; with no rug data the safety gate counts as passed, and every such
  token shows a red **"no rug check"** tag and a red "not checked" safety pill (`UNCHECKED` in `scan/build_block.py`,
  mirrored in `site/page.html`). Keep the tag whenever this exception applies. If a rug service adds Elysium, wire it
  into `fetch/safety.py` and the exception stops applying by itself (it only covers tokens with no rug data).

## Smaller tokens, breakouts and the wider search (owner, 11 Nov 2026)

- **◌ Early watch** (experimental): `$200k–$500k` band (`e`, `MCAP_E`), searched on the core chains only
  (`EARLY_CHAINS` in `fetch/main.py`). Rule: at least 1 day old, buyers 50%+ (not 90%+), liquidity gate, not
  collapsing, no wash trading, no honeypot, rug checks not failed. **Its own list** — never on the four main lists and
  never in a Telegram alert until a review approves it. Logged as `EARLYHIST` (list code `E`).
- **↗ Breakouts:** a token seen in the $200k–$2m bands in the last 7 days (`breakout_watch` in `fetch/main.py`) that is
  now above $2m (band `b`), shown for **3 days** from the first scan it appears (`bko`). Logged as `BRKHIST` (code `B`).
- The four main lists take only the $500k–$2m band (`mainband` / `mainBand`); near-misses and narrative counts too.
  The pattern study and the older Review tables leave the new bands out so their numbers stay comparable.
- **"second look"** tag (green): under 7 days old, seen at the previous scan, price up more than 10% since then and
  55%+ buyers (`second_look`, field `sl`).
- **Wider search:** discovery also reads GeckoTerminal's newest pools (page 1) and most-trades pools (pages 1–2) per
  chain. Tokens found only that way carry `ws: 1`; the Review tab compares them with the rest. Judged at the
  **22 Nov and 6 Dec 2026** reviews: keep it only if those extra tokens do at least as well.
- Same rules in `scan/build_block.py` and `site/page.html`; `scan/verify_page.py` checks both new lists.

## Lists, score and tags (owner's review of the back-tests, 8 Nov 2026)

- **Four main lists** (plus Breakouts and Early watch, above): Shortlist, Pullback, Igniting and Momentum. A token on
  another list stays there. **Runners was removed on 25 Dec 2026** (owner: 0 of its 34 picks ever doubled, −$96 per $100).
  Its old rows (`RUNHIST`, list code `U`) stay in Price tracking, the CSVs and the studies and are still re-priced;
  `is_run` stays in the code only for the Review tab's back-test (block 5).
- **Under $100 traded per wallet in 24h blocks every list** (owner, 25 Dec 2026): part of the "not wash-like" gate
  (`_lowpw`, limit `WARN["perWallet"]`), shown as a red "unusual trading" chip. Back-test: 4% of these doubled vs 15%.
- **Score (0–100)** on every token, lists sorted highest first. Rebuilt 25 Dec 2026 (owner, on cleaned prices): 24h move
  +100–300% 35, age 1–7 days 25, Solana/BSC/Ethereum 25, mcap $1–2m 15. Buyer share 70–90% (was 25), turnover 10×+
  (was 10) and has X/site (was 5) lost their points — no steady edge in both halves. Same rules in
  `scan/build_block.py` (`score`) and `site/page.html` (`score`); the points table and back-test results are shown
  under "How the Score works" in the How to use tab. Change the points only after a review, in both places.
  The new points were chosen on all data up to 25 Dec, so they are **not proven yet**: Review block 4b (`score_compare`)
  compares old and new on tokens first seen after the change. Judged at the 4 Jan 2027 review.
- **"Has an X or a site" is a warning, not a gate** (`SOFT_GATES`): it is still shown, with a grey "no X / site" tag,
  but never keeps a token off a list.
- **"tracks an asset"** (grey tag): price stayed within ~15% over 7 days (`run` ≤ 1.15 and `retr` ≤ 13). Never removed;
  always sorted to the bottom of every list and of the token table. Decided by price behaviour, not by type label
  (type labels wrongly caught PSTR, FLOAT and HYDX, which pumped).
- **Robinhood Chain:** no extra hard bar (back-test: it would have dropped 28 of its 30 winners). The score ranks
  weak Robinhood tokens lower instead.
- **Bi-weekly review:** the owner reviews the dashboard every other Sunday (summary around 11am SGT). Rule changes
  only after the owner approves.
- **Review tab** (`#review`): every back-test from the 8 Nov 2026 review, recalculated from all snapshots at every scan
  by `scan/review_study.py` (run after the pattern study in the workflow; injected between `/*REVIEW-START*/` and
  `/*REVIEW-END*/`). It also writes `site/review.json` (read by the review task) and, on the first scan on or after
  each review Sunday (every 14 days from 8 Nov 2026), appends the headline numbers to `site/review-history.json`,
  shown in brackets on the tab. When a rule changes after a review, update the matching test there too.
- **Days to 2× / 5× / 10×** columns in Track record, near-misses and Price tracking come from the same study.

## Warning tags (owner, 25 Dec 2026)

- Three orange tags, **shown and measured only**: no list, Score, sort order or Telegram alert may read them until a review approves it.
  **few big holders** (top 10 wallets 40%+, pools/burned left out), **linked wallets** (one RugCheck group linked to 20%+ of the
  coins; Solana), **creator's past coins failed** (3+ other coins, all under $10k; Solana). A fourth, **unusual trading**
  (under $100 traded per wallet in 24h), was promoted the same day into the "not wash-like" gate — it now blocks lists.
- Data: `wallet_checks` in `fetch/safety.py` (one RugCheck full report per Solana token, daily scan only) and the holder lists
  already read from GoPlus / Blockscout. Fields `wt10`, `lnk`, `crn`, `crf`. **Never write Solana holder data into `t10`**: the safety
  gate reads `t10`, so that would change the lists. No data = no tag.
- Same rules in `warn_tags` (`scan/build_block.py`) and `warnTags` (`site/page.html`); `scan/verify_page.py` compares them.
  Results per tag are in the Review tab (block 13). On 25 Dec 2026, among first-seen $500k-2m tokens, under $100 per wallet
  did worse (4% doubled vs 15%). "6+ trades per wallet" did not (19% vs 13%), so the owner had it removed from the tag.

## Narrative labels

- **"Utilities"** = tools, DeFi, trading infrastructure, data, and general infrastructure. Not launchpads.
- **"Launchpad / infra"** = launchpads only.
- **"Gaming"** = gaming / GameFi tokens get their own label, not Utilities.
  Detected from GeckoTerminal's category tags only — no keyword matching on names or descriptions.
- Every token shows its **type tag** (dashed chip) beside its chain, in **every** section that lists tokens
  (Shortlist, Pullback, Igniting, Momentum, token list, age cards, Narrative, Playbook, Track record,
  near-misses, Price tracking). No type → the tag says **"Unclassified"**.
- A token that plainly fits two types shows **both tags** (e.g. PUMP: Launchpad / infra + Classic memes).
  The first tag is the one used for grouping (Playbook "by narrative") and for the narrative counts.
- Well-known projects whose name misleads are fixed in `KNOWN_PROJECTS` in `scan/auto_nar.py`; those
  labels replace any older label on the next scan.
- **Where labels come from** (`scan/auto_nar.py`, each step only if the one before found nothing — owner's order,
  8 Nov 2026): 1. ticker / name / website address; 2. the creator's launch description (Solana: the token's own
  on-chain metadata link, read through IPFS gateways that answer GitHub — `IPFS_GATEWAYS`); 3. the DexScreener
  profile description; 4. GeckoTerminal profile + categories and the token's website title. Vague text stays
  "Unclassified" — never guess. EVM launchpads (four.meme, Clanker) block GitHub or need a paid key, so they are
  not used.

## Tracking

- **No per-token 2x sell target.** Do not add one.
- **Keep** the "reached 2x / 5x / 10x" counts in the track record and in the alerts.
- Keep the **Price tracking** tab.
- Keep the **Momentum** list, including **Robinhood Chain** (chains: Solana, BSC, Robinhood Chain, Elysium).
- Track record and Price tracking show these six outcome tiles: **2x, 5x, 10x, Down 50%, Down 100%**
  and **"In between −49% to +99%"**. Keep all six.

## Price checks (25 Dec 2026)

- **False zeros:** DexScreener leaves quiet pairs out of its answer; they used to be saved as price 0 ("dead"). **False jumps:**
  a pool emptied by its creator shows a frozen, absurd price (e.g. 299x) nobody can sell at; it used to count as "10x".
- `quotes` in `fetch/reprice.py` now asks **GeckoTerminal** (price + pool size) about every missing pair, pool under $1,000
  and jump above 5x. 0 = confirmed gone. Not confirmed = left out, asked again next scan (max 45 calls per scan). Scans
  checked this way carry `PRICES_CHECKED`. The quick check's Micro watch and List watch use the same function.
- Older snapshots are never edited. `scan/price_clean.py` leaves their false zeros and false jumps out for the page builder,
  the pattern study and the review study, and the builder works out every logged row's peak and low again at each scan.
  Never read `PRICES` from old snapshots without it. Counts are in `latest/status.json` (`reprice` → `second_source`).

## To-do: where the code does not match these rules yet

Recorded 18 Oct 2026. Not fixed yet — only change these when the owner asks.

- [ ] **Pot percentages are missing.** The Playbook in `site/page.html` shows tiers A/B/C
      but no allocation %. Add pot % that sums to 100, biggest share to A.
- [ ] **Pot C shows in every mode.** It is labelled "Easy mode only" but still appears in
      Mixed and Hard mode. It should be empty / 0% unless the verdict is Easy mode.
- [x] **Gaming tagged as Utilities.** `scan/auto_nar.py` maps "gaming" and "gamefi" to
      "Utilities". Give them a new "Gaming" label instead. *(Done 18 Oct 2026.)*
- [x] **Out-of-date schedule notes.** `README.md` says 10:45 SGT and a comment in
      `fetch/main.py` says 21:30 SGT. The real times are 9:30am and 8:07pm (the workflow file is correct). *(Done 18 Oct 2026.)*
- [ ] **Retag existing gaming tokens.** Tokens tagged "Utilities" before 18 Oct 2026 keep that
      label, because the page builder reuses yesterday's narrative. Retag the gaming ones to "Gaming".
- [x] **Offline test fails after 3pm SGT.** `tests/run_offline.py` looks for `snapshots/<day>/`,
      but runs after 3pm SGT save to `snapshots/<day>-pm/`. Make the test look in the right folder. *(Done 18 Oct 2026.)*

## Explanations on the page

- Keep the **"How to use" tab** (`#howto` in `site/page.html`): what the page is for, a daily checklist,
  the **live scoreboard** (worked out in the browser from the track-record data, so it updates every scan)
  and one card per section.
- Every section title and table column heading shows a **hover explanation** (what it is + how to use it),
  from `SECTION_TIPS` and `COL_TIPS` in `site/page.html`. When a section or column is added or renamed,
  add or update its explanation there in plain English.

## Working in this repo

- Explain changes to the owner in plain English — they are not a programmer.
- Do not change code unless the owner asks for it in that session.
- `snapshots/` and `latest/` are written by the bot. Do not hand-edit them.
- `site/page.html`: the page design (layout, labels, tiles, the code that draws the page) may be
  edited **only when the owner asks**. Never touch the data section between `/*DATA-START*/` and
  `/*DATA-END*/` (or `/*PATTERN-START*/` … `/*PATTERN-END*/`, `/*REVIEW-START*/` … `/*REVIEW-END*/`) — the bot replaces it every scan.
- The other files in `site/` (CSVs, `summary.json`, `nar_auto.json`, `pattern-nar.json`, `review.json`,
  `review-history.json`, `micro-watch.json`, `list-watch.json`) are written by the bot. Do not hand-edit them.
