import { fetchJson } from "../http";
import type { Signal } from "../types";
import type { Source } from "./types";

const PREFIXES = ["how to", "how do i", "why", "can i", "should i", "best", "what is", "is"];
const SUFFIXES = ["vs", "for", "not working", "alternative"];
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * Google / YouTube query suggestions via the public suggest endpoint (keyless, unofficial,
 * but long-stable). Requests are spaced out. Suggestions are the audience's own phrasing.
 */
export const autocomplete: Source = {
  name: "autocomplete",
  async fetchSignals(config, ctx) {
    const { seed_terms, engines } = config.sources.autocomplete;
    const queries = seed_terms.flatMap((t) => [t, ...PREFIXES.map((p) => `${p} ${t}`), ...SUFFIXES.map((s) => `${t} ${s}`)]);
    const seen = new Set<string>();
    const out: Signal[] = [];
    let attempts = 0;
    let failed = 0;
    for (const engine of engines) {
      for (const q of queries) {
        attempts++;
        try {
          const params = new URLSearchParams({ client: "firefox", q, hl: "en" });
          if (engine === "youtube") params.set("ds", "yt");
          const data = await fetchJson<[string, string[]]>(`https://suggestqueries.google.com/complete/search?${params}`);
          for (const s of data[1] ?? []) {
            const key = s.toLowerCase();
            if (seen.has(key) || key === q.toLowerCase()) continue;
            seen.add(key);
            const url = engine === "youtube" ? `https://www.youtube.com/results?search_query=${encodeURIComponent(s)}` : `https://www.google.com/search?q=${encodeURIComponent(s)}`;
            out.push({ source: "autocomplete", url, title: s, publishedAt: new Date().toISOString() });
          }
        } catch (err) {
          failed++;
          if (failed <= 3) ctx?.warn(`"${q}" (${engine}): ${err instanceof Error ? err.message : err}`);
        }
        await sleep(150);
      }
    }
    if (attempts && failed === attempts) throw new Error("every suggest request failed");
    return out;
  },
};
