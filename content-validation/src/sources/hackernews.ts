import { fetchJson, stripHtml, truncate } from "../http";
import type { Signal } from "../types";
import type { Source } from "./types";
import { cutoffFor } from "./types";

interface Algolia {
  hits: { objectID: string; title: string | null; story_text?: string | null; points: number | null; num_comments: number | null; created_at: string }[];
}

/** Official HN Search API (Algolia). Engagement = points + 2 * comments. */
export const hackernews: Source = {
  name: "hn",
  async fetchSignals(config, ctx) {
    const { keywords } = config.sources.hackernews;
    const since = Math.floor(cutoffFor(config) / 1000);
    const byUrl = new Map<string, Signal>();
    let failed = 0;
    for (const kw of keywords) {
      try {
        const q = new URLSearchParams({ query: kw, tags: "story", numericFilters: `created_at_i>${since}`, hitsPerPage: "50" });
        const data = await fetchJson<Algolia>(`https://hn.algolia.com/api/v1/search_by_date?${q}`);
        for (const h of data.hits) {
          if (!h.title) continue;
          const url = `https://news.ycombinator.com/item?id=${h.objectID}`;
          byUrl.set(url, {
            source: "hn",
            url,
            title: h.title,
            text: h.story_text ? truncate(stripHtml(h.story_text), 500) : undefined,
            engagement: (h.points ?? 0) + 2 * (h.num_comments ?? 0),
            publishedAt: h.created_at,
          });
        }
      } catch (err) {
        failed++;
        ctx?.warn(`"${kw}": ${err instanceof Error ? err.message : err}`);
      }
    }
    if (keywords.length && failed === keywords.length) throw new Error("every HN query failed");
    return [...byUrl.values()];
  },
};
