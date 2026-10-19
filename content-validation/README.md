# Content radar

Weekly pipeline that finds what your audience is asking, scores demand, checks what competitors already
published, proposes an angle, and emails a digest. It never posts anything.

```
config.yaml → discover → cluster/dedupe → demand score → competitive scan → angle → SQLite + CSV → digest (md + email)
```

TypeScript on Node 20.6+ (run with `tsx`, no build step). SQLite via `better-sqlite3`, Anthropic SDK, zod everywhere.

## Setup

```bash
cd content-validation
npm install
cp .env.example .env      # fill in the keys you need (see below)
# edit config.yaml: niche, positioning, subreddits, seed terms, email
npm run dry-run           # full pipeline, no DB writes, no email, digest printed to the terminal
npm run weekly            # the real thing
```

Keys: `ANTHROPIC_API_KEY` + `ANTHROPIC_MODEL` (always required, the model id is never hardcoded),
`SEARCH_API_KEY` (competitive scan; provider chosen in `search.provider`), Reddit app credentials
(create a "script" app at reddit.com/prefs/apps) if `sources.reddit` is on, `RESEND_API_KEY` or `SMTP_URL`
for email, `YOUTUBE_API_KEY` and `GOOGLE_SERVICE_ACCOUNT_JSON` only if those features are enabled.
Anything missing only fails the part that needs it; the run continues.

## What each step does

1. **Discover.** Every enabled source returns signals from the last `lookback_days`. Only question- or problem-like ones are kept
   (`?`, "how do I", "anyone else", "struggling with", complaints...; add your own regexes in `discover.extra_patterns`).
   Autocomplete suggestions and RSS feeds with `filter: false` skip that filter.
2. **Cluster & dedupe.** One LLM call groups new signals into ideas and either points each group at an existing idea
   (evidence attached, `times_seen` +1) or creates a new one. Signal URLs already stored are dropped first, so
   **re-running the same week creates no duplicates, costs no tokens and doesn't inflate `times_seen`**.
3. **Demand score (1-5).** Deterministic, no LLM: number of signals, number of sources, engagement (log scale), autocomplete
   presence, recurrence (`times_seen`), and up to ±0.75 from how *similar past ideas* performed once you've logged results
   (needs ≥3 results of a metric to know what "typical" is). The reasoning string is stored with the score. Weights live in
   `src/pipeline/score.ts`. Ideas under `min_demand_score` are stored and skipped for steps 4-5.
4. **Competitive scan.** Web search → top `competitors_per_idea` pages (forums/social excluded via `search.exclude_domains`,
   robots.txt respected, pages that fail are skipped) → one LLM call per idea records format, depth, freshness, covers, misses,
   plus a summary of common approach / gaps / outdated areas. Re-scanned only after `competitor_refresh_days`.
5. **Angle.** "Everything on X is Y, nobody does Z", `why_me`, `test_format`, `confidence`. If there is no real gap
   the model is told to say so (`has_gap = false`); those ideas appear under "Checked, no clear gap", never in the top picks.
6. **Store.** SQLite (`data/tracker.db`) + `tracker.csv` after each run; optional Google Sheets sync.
7. **Digest.** `reports/YYYY-MM-DD.md` and email: top 3, other new ideas, recurring, results since last run vs. prediction,
   failed sources, token usage and estimated cost (set `llm.*_price_per_mtok` for the dollar figure).

`max_ideas_per_run` caps both new ideas per clustering call and ideas taken through steps 4-5.
Cost is roughly: 1 clustering call + 2 calls per analysed idea.

## Config

Everything is in `config.yaml` (zod-validated; errors name the bad key). Paths in `storage` are relative to the config file.
Values in the shipped file are examples. Source specifics:

| Source | Needs | Engagement means | Notes |
|---|---|---|---|
| `reddit` | Reddit app credentials | score + 2×comments | Official OAuth API; `new` + `top` of the lookback window |
| `hackernews` | nothing | points + 2×comments | Algolia HN Search API |
| `rss` | nothing | none | Any RSS/Atom feed. `https://www.reddit.com/r/<sub>/.rss` works as a keyless fallback for Reddit |
| `autocomplete` | nothing | none | Google (and optionally YouTube) suggest endpoint; unofficial but keyless. Seeds are expanded with "how to", "why", "vs"... |
| `youtube` | `YOUTUBE_API_KEY` | comment likes | Pulls top comments of recent popular videos per seed term (that's where the questions are) |

A failing source is logged, returns nothing, and is listed under **Sources that failed** in the digest. Partial failures
(one subreddit or feed out of several) are listed as `source (partial)`. Feeds are fetched as feeds; robots.txt is enforced for competitor page fetches.

## Dashboard

`dashboard.html` is regenerated after every run (or `npm run dashboard`): one self-contained file, no server. Open it in a browser to
sort and filter ideas, expand one to see the angle, evidence, competitor gaps and your results. It is read-only; statuses and results
are still changed with `npm run result`. `npm run demo` builds one from live signals with a stubbed model.

## Adding a source

1. Create `src/sources/mysource.ts` exporting a `Source`:
   ```ts
   export const mysource: Source = {
     name: "mysource",
     async fetchSignals(config, ctx) {
       // return Signal[]; throw if the whole source is unusable; ctx?.warn("...") for partial problems
     },
   };
   ```
2. Add its settings to `ConfigSchema.sources` in `src/config.ts` (with `enabled`) and register it in `src/sources/index.ts`.
3. Enable it in `config.yaml`.

## Logging results

```bash
npm run result -- --idea 12 --url https://x.com/you/status/1 --platform x --metric saves --value 42 --notes "thread, posted Tue"
npm run result -- --csv results.csv      # columns: idea,url,platform,published_at,metric,value,notes (all-or-nothing)
npm run result -- --idea 12 --status won # new | shortlisted | testing | won | parked
```

Idea ids are in `tracker.csv` and the digest (`#12`). Results show up in the next digest, compared to your typical value for
that metric, and feed the "similar past ideas" part of the score. Use consistent metric names (`saves`, `leads`...).

## GitHub Actions

`.github/workflows/content-radar.yml` (repo root) runs Mondays 06:00 UTC (07:00 Lagos) and on manual dispatch (with a dry-run toggle).

1. Add repo secrets (Settings → Secrets and variables → Actions) for the variables you use: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`,
   `SEARCH_API_KEY`, `REDDIT_*`, `RESEND_API_KEY`/`SMTP_URL`, etc.
2. Settings → Actions → General → Workflow permissions: allow read and write (the job commits state back).
3. Run it once via *Actions → Content radar → Run workflow* with dry run on, then off.

**State is committed back to the repo** (`data/tracker.db`, `tracker.csv`, `reports/`) rather than uploaded as an artifact: the
DB *is* the memory (`times_seen`, results history), artifacts expire, and committing gives you versioned CSV diffs and reports for free.
Cost: a small binary diff per week. Commits carry `[skip ci]`, but if your host redeploys on every push to `main`, either
keep this in its own repo or point the workflow at a dedicated branch.

Running somewhere else (n8n, VPS cron, serverless): it's just `npm ci && npm run weekly` with the env vars set and a persistent `data/` folder.

## Tests

`npm test` runs an offline end-to-end test with a fake model, fake sources and a mocked `fetch` (no keys needed):
dedupe on re-run, a broken source not breaking the run, forum exclusion, dry-run writing nothing, score behaviour.
`npm run typecheck` for types.
