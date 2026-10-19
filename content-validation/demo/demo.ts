// Local demo: REAL signals (Reddit RSS + Google autocomplete), STUBBED model/search/competitor pages.
// No keys needed. Writes to a temp folder, never to your tracker.
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { parseConfig, resolvePath } from "../src/config";
import { setLlmClient } from "../src/llm";
import { runWeekly } from "../src/run";
import { Store } from "../src/store";

const dir = mkdtempSync(join(tmpdir(), "radar-demo-"));
const config = parseConfig(
  {
    niche: "Webflow and frontend development for small businesses",
    positioning: "Web designer/developer in Lagos, ~5 years, Webflow builds, CMS migrations",
    audience: "Small business owners and junior web designers",
    lookback_days: 30, min_demand_score: 1.5, max_ideas_per_run: 6,
    sources: {
      rss: { enabled: true, feeds: ["https://www.reddit.com/r/webflow/.rss"] },
      hackernews: { enabled: true, keywords: ["webflow", "website builder", "cms"] },
      autocomplete: { enabled: true, seed_terms: ["webflow cms"] },
      reddit: { enabled: true, subreddits: ["webflow"] }, // no creds -> shows failure handling
    },
  },
  dir,
);
process.env.SEARCH_API_KEY = "demo";

const TOPICS: [string, RegExp][] = [
  ["Webflow CMS limits and structure", /cms|collection|item/i],
  ["Webflow pricing and hosting costs", /pric|cost|plan|hosting|worth/i],
  ["Webflow vs other builders", /vs\b|framer|wordpress|alternative/i],
  ["Custom code and interactions in Webflow", /code|javascript|interaction|animation|gsap/i],
  ["Getting clients and freelancing", /client|freelanc|hire|hiring|portfolio/i],
];
setLlmClient({
  async complete({ system, user }) {
    let j: unknown;
    if (system.includes("deduplicated")) {
      const sigs = [...user.matchAll(/^\[(\d+)\][^\n]*$/gm)].map((m) => ({ id: +m[1], line: m[0] }));
      j = {
        ideas: TOPICS.map(([title, re]) => ({
          existing_idea_id: null, title, description: `Recurring questions about: ${title.toLowerCase()}.`, search_query: title.toLowerCase(),
          signal_ids: sigs.filter((s) => re.test(s.line)).map((s) => s.id),
        })).filter((i) => i.signal_ids.length),
      };
      // each signal in one idea only
      const seen = new Set<number>();
      for (const i of (j as any).ideas) { i.signal_ids = i.signal_ids.filter((n: number) => !seen.has(n) && seen.add(n)); }
      (j as any).ideas = (j as any).ideas.filter((i: any) => i.signal_ids.length);
    } else if (system.includes("analysing")) {
      const n = [...user.matchAll(/^--- \[(\d+)\]/gm)].length;
      j = { pieces: Array.from({ length: n }, (_, index) => ({ index, format: ["blog post", "listicle", "video transcript"][index % 3], depth: ["shallow", "medium"][index % 2], freshness: "2023", covers: "the basics and a feature tour", misses: "real client examples and edge cases" })), summary: { common_approach: "Generic feature walkthroughs", gaps: ["no real client scenarios"], outdated: ["pre-2024 Designer UI"] } };
    } else {
      j = { has_gap: !/^Idea: .*pricing/im.test(user), angle: /^Idea: .*pricing/im.test(user) ? "No clear gap: pricing pages are current and thorough." : "Everything on this is a feature tour, nobody walks through a real client project end to end.", why_me: "5 years of client Webflow builds.", test_format: "60s screen-recorded video", confidence: "medium" };
    }
    return { text: JSON.stringify(j), inputTokens: 2500, outputTokens: 600 };
  },
});
const realFetch = globalThis.fetch;
globalThis.fetch = (async (input: any, init?: any) => {
  const url = String(input);
  if (url.includes("api.search.brave.com")) return Response.json({ web: { results: ["https://blog.example/guide", "https://agency.example/tips", "https://docs.example/intro"].map((u) => ({ url: u, title: u, description: "" })) } });
  if (url.endsWith("/robots.txt") && url.includes(".example")) return new Response("", { status: 404 });
  if (url.includes(".example")) return new Response(`<html><head><title>Guide</title></head><body><article>${"<p>This guide walks through the platform features step by step for beginners. </p>".repeat(10)}</article></body></html>`, { headers: { "content-type": "text/html" } });
  return realFetch(input, init);
}) as typeof fetch;

console.log(`Demo dir: ${dir}\n`);
const store = Store.open(resolvePath(config, config.storage.db));
await runWeekly(config, store, {});
console.log("\n──────── tracker.csv (first lines) ────────");
console.log(readFileSync(resolvePath(config, config.storage.csv), "utf8").split("\n").slice(0, 4).join("\n").slice(0, 900));
console.log("\nDashboard: " + resolvePath(config, config.storage.dashboard));
store.close();
