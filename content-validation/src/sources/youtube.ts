import { fetchJson, truncate } from "../http";
import type { Signal } from "../types";
import type { Source } from "./types";
import { cutoffFor } from "./types";

interface SearchRes { items: { id: { videoId: string } }[] }
interface CommentsRes {
  items: { snippet: { topLevelComment: { id: string; snippet: { textDisplay: string; likeCount: number; publishedAt: string } } } }[];
}

/**
 * YouTube Data API v3. For each seed term: recent popular videos, then their top comments, because
 * comments are the audience asking questions. Engagement = comment likes. Quota: ~100 units per
 * search + 1 per comment page, against a 10,000/day default.
 */
export const youtube: Source = {
  name: "youtube",
  async fetchSignals(config, ctx) {
    const key = process.env.YOUTUBE_API_KEY;
    if (!key) throw new Error("YOUTUBE_API_KEY is not set");
    const { seed_terms } = config.sources.youtube;
    const after = new Date(Math.max(cutoffFor(config), Date.now() - 90 * 86_400_000)).toISOString(); // comments on older videos are mostly stale
    const out: Signal[] = [];
    let failed = 0;
    for (const term of seed_terms) {
      try {
        const q = new URLSearchParams({ part: "id", type: "video", q: term, order: "viewCount", maxResults: "5", publishedAfter: after, key });
        const videos = await fetchJson<SearchRes>(`https://www.googleapis.com/youtube/v3/search?${q}`);
        for (const v of videos.items) {
          try {
            const c = new URLSearchParams({ part: "snippet", videoId: v.id.videoId, order: "relevance", maxResults: "50", textFormat: "plainText", key });
            const comments = await fetchJson<CommentsRes>(`https://www.googleapis.com/youtube/v3/commentThreads?${c}`);
            for (const item of comments.items) {
              const { id, snippet } = item.snippet.topLevelComment;
              out.push({
                source: "youtube",
                url: `https://www.youtube.com/watch?v=${v.id.videoId}&lc=${id}`,
                title: truncate(snippet.textDisplay.replace(/\s+/g, " "), 140),
                text: truncate(snippet.textDisplay, 500),
                engagement: snippet.likeCount,
                publishedAt: snippet.publishedAt,
              });
            }
          } catch {
            // comments disabled on this video: expected, skip quietly
          }
        }
      } catch (err) {
        failed++;
        ctx?.warn(`"${term}": ${err instanceof Error ? err.message : err}`);
      }
    }
    if (seed_terms.length && failed === seed_terms.length) throw new Error("every YouTube search failed");
    return out;
  },
};
