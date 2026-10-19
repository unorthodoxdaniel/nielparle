import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { parseConfig, resolvePath } from "../src/config";
import { parseCsv } from "../src/export";
import { setLlmClient } from "../src/llm";
import { isProblemLike } from "../src/pipeline/discover";
import { scoreIdea } from "../src/pipeline/score";
import { runWeekly } from "../src/run";
import { parseFeed } from "../src/sources/rss";
import type { Source } from "../src/sources";
import { Store } from "../src/store";
import type { Signal } from "../src/types";

const dir = mkdtempSync(join(tmpdir(), "radar-"));
const config = parseConfig(
  {
    niche: "Webflow", positioning: "freelancer", audience: "small businesses", min_demand_score: 1.5,
    sources: { rss: { enabled: true } },
    digest: {}, // no email_to: email is skipped
  },
  dir,
);

const sig = (n: number, extra: Partial<Signal> = {}): Signal => ({
  source: "reddit", url: `https://reddit.com/r/webflow/${n}`, title: `How do I migrate my CMS, attempt ${n}?`, engagement: 40 * n, publishedAt: new Date().toISOString(), ...extra,
});
let batch: Signal[] = [sig(1), sig(2)];
const good: Source = { name: "good", fetchSignals: async () => batch };
const broken: Source = { name: "broken", fetchSignals: async () => { throw new Error("HTTP 503 from broken.example"); } };

const realFetch = globalThis.fetch;
let llmCalls = 0;

before(() => {
  process.env.SEARCH_API_KEY = "test";
  setLlmClient({
    async complete({ system, user }) {
      llmCalls++;
      let json: unknown;
      if (system.includes("deduplicated content ideas")) {
        const ids = [...user.matchAll(/^\[(\d+)\]/gm)].map((m) => Number(m[1]));
        const existing = user.match(/^#(\d+):/m);
        json = { ideas: [{ existing_idea_id: existing ? Number(existing[1]) : null, title: "Migrating a CMS to Webflow", description: "People ask how to move their CMS content.", search_query: "migrate cms to webflow", signal_ids: ids }] };
      } else if (system.includes("analysing competing articles")) {
        const n = [...user.matchAll(/^--- \[(\d+)\]/gm)].length;
        json = { pieces: Array.from({ length: n }, (_, index) => ({ index, format: "blog post", depth: "shallow", freshness: "2022", covers: "basics", misses: "edge cases" })), summary: { common_approach: "listicle", gaps: ["no real migration"], outdated: ["2022 UI"] } };
      } else {
        json = { has_gap: true, angle: "Everything on CMS migration is a listicle, nobody shows a real one.", why_me: "Did several.", test_format: "60s video", confidence: "medium" };
      }
      return { text: "```json\n" + JSON.stringify(json) + "\n```", inputTokens: 100, outputTokens: 50 };
    },
  });
  const page = `<html><head><title>Guide</title></head><body><article>${"<p>Migrating content between systems takes planning and care across many steps. </p>".repeat(12)}</article></body></html>`;
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes("api.search.brave.com")) {
      return Response.json({ web: { results: ["https://a.example/post", "https://www.reddit.com/r/x/1", "https://b.example/guide"].map((u) => ({ url: u, title: u, description: "d" })) } });
    }
    if (url.endsWith("/robots.txt")) return new Response("not found", { status: 404 });
    return new Response(page, { headers: { "content-type": "text/html" } });
  }) as typeof fetch;
});
after(() => {
  globalThis.fetch = realFetch;
  setLlmClient(undefined);
});

const quiet = { log: () => {} };

test("full run: ideas created, failing source reported, forums skipped as competitors", async () => {
  const store = Store.open(resolvePath(config, config.storage.db));
  const { markdown } = await runWeekly(config, store, { sources: [good, broken], ...quiet });
  const ideas = store.allIdeas();
  assert.equal(ideas.length, 1);
  assert.ok(ideas[0].angle && ideas[0].demand_score);
  assert.deepEqual(store.competitorsFor(ideas[0].id).map((c) => new URL(c.url).host), ["a.example", "b.example"]);
  assert.match(markdown, /Sources that failed/);
  assert.match(markdown, /broken/);
  assert.match(markdown, /Everything on CMS migration/);
  assert.ok(existsSync(resolvePath(config, config.storage.csv)));
  assert.equal(readdirSync(resolvePath(config, config.storage.reports_dir)).length, 1);
  store.close();
});

test("re-running the same week creates no duplicates, no LLM calls, no times_seen bump", async () => {
  const store = Store.open(resolvePath(config, config.storage.db));
  const before = llmCalls;
  await runWeekly(config, store, { sources: [good], ...quiet });
  assert.equal(store.allIdeas().length, 1);
  assert.equal(store.allIdeas()[0].times_seen, 1);
  assert.equal(llmCalls, before);
  store.close();
});

test("new evidence for a known idea merges into it and bumps times_seen", async () => {
  const store = Store.open(resolvePath(config, config.storage.db));
  batch = [sig(3)];
  await runWeekly(config, store, { sources: [good], ...quiet });
  const [idea] = store.allIdeas();
  assert.equal(store.allIdeas().length, 1);
  assert.equal(idea.times_seen, 2);
  assert.equal(store.signalsFor(idea.id).length, 3);
  store.close();
});

test("dry run writes nothing", async () => {
  const dryDir = mkdtempSync(join(tmpdir(), "radar-dry-"));
  const dryConfig = parseConfig({ ...{ niche: "n", positioning: "p", audience: "a" } }, dryDir);
  const store = Store.open(resolvePath(dryConfig, dryConfig.storage.db), true);
  batch = [sig(10), sig(11)];
  await runWeekly(dryConfig, store, { dryRun: true, sources: [good], ...quiet });
  store.close();
  assert.deepEqual(readdirSync(dryDir), []);
});

test("scoring rises with breadth, engagement, recurrence and autocomplete", () => {
  const store = Store.open(":memory:");
  const run = store.startRun();
  const weak = store.insertIdea({ title: "Weak", description: "x" }, run);
  store.attachSignals(weak, [sig(1, { engagement: 1, url: "u1" })], run);
  const strong = store.insertIdea({ title: "Strong", description: "y" }, run);
  store.attachSignals(strong, [sig(1, { url: "s1", engagement: 400 }), sig(2, { url: "s2", source: "hn", engagement: 300 }), sig(3, { url: "s3", engagement: 200 }), { source: "autocomplete", url: "s4", title: "t" }], run);
  store.db.prepare("UPDATE ideas SET times_seen = 3 WHERE id = ?").run(strong);
  const a = scoreIdea(store, store.getIdea(weak)!).score;
  const b = scoreIdea(store, store.getIdea(strong)!).score;
  assert.ok(a < 2 && b > 4 && b <= 5, `${a} ${b}`);
});

test("past results from similar ideas move the score", () => {
  const store = Store.open(":memory:");
  const run = store.startRun();
  const past = store.insertIdea({ title: "Webflow CMS migration guide", description: "moving cms content" }, run);
  const filler = [1, 2, 3].map((n) => store.insertIdea({ title: `Other ${n}`, description: "zzz" }, run));
  store.addResult({ ideaId: past, metricName: "saves", metricValue: 400 });
  filler.forEach((id) => store.addResult({ ideaId: id, metricName: "saves", metricValue: 50 }));
  const fresh = store.insertIdea({ title: "Webflow CMS migration checklist", description: "moving cms content safely" }, run);
  const base = scoreIdea(store, store.getIdea(fresh)!, new Map()).score;
  const withHistory = scoreIdea(store, store.getIdea(fresh)!).score;
  assert.ok(withHistory > base, `${withHistory} vs ${base}`);
});

test("problem filter, feed parser, csv parser", () => {
  assert.ok(isProblemLike({ source: "x", url: "u", title: "Anyone else struggling with CMS limits" }));
  assert.ok(!isProblemLike({ source: "x", url: "u", title: "Announcing our new template pack" }));
  const rss = `<rss><channel><item><title>Q?</title><link>https://a/1</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate><description>&lt;p&gt;hi&lt;/p&gt;</description></item></channel></rss>`;
  assert.deepEqual(parseFeed(rss).map((i) => [i.title, i.url, i.text]), [["Q?", "https://a/1", "hi"]]);
  const atom = `<feed><entry><title>T</title><link rel="alternate" href="https://a/2"/><updated>2024-01-01T00:00:00Z</updated></entry></feed>`;
  assert.equal(parseFeed(atom)[0].url, "https://a/2");
  assert.deepEqual(parseCsv('a,b\n"x, y","say ""hi"""\n'), [["a", "b"], ["x, y", 'say "hi"']]);
});
