import { fetchJson, fetchRetry, truncate } from "../http";
import type { Source } from "./types";
import { cutoffFor } from "./types";
import type { Signal } from "../types";

interface RedditListing {
  data: { children: { data: { id: string; title: string; selftext?: string; permalink: string; score: number; num_comments: number; created_utc: number; stickied?: boolean } }[] };
}

async function accessToken(): Promise<{ token: string; userAgent: string }> {
  const id = process.env.REDDIT_CLIENT_ID;
  const secret = process.env.REDDIT_CLIENT_SECRET;
  const userAgent = process.env.REDDIT_USER_AGENT;
  if (!id || !secret || !userAgent) throw new Error("REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET / REDDIT_USER_AGENT must be set");
  const res = await fetchRetry("https://www.reddit.com/api/v1/access_token", {
    method: "POST",
    headers: { authorization: `Basic ${Buffer.from(`${id}:${secret}`).toString("base64")}`, "content-type": "application/x-www-form-urlencoded", "user-agent": userAgent },
    body: "grant_type=client_credentials",
  });
  if (!res.ok) throw new Error(`Reddit auth failed: HTTP ${res.status}`);
  const body = (await res.json()) as { access_token?: string };
  if (!body.access_token) throw new Error("Reddit auth returned no token");
  return { token: body.access_token, userAgent };
}

const timeWindow = (days: number) => (days <= 1 ? "day" : days <= 7 ? "week" : days <= 31 ? "month" : "year");

/** Official Reddit API (app-only OAuth). Engagement = score + 2 * comments. */
export const reddit: Source = {
  name: "reddit",
  async fetchSignals(config, ctx) {
    const { subreddits } = config.sources.reddit;
    if (!subreddits.length) return [];
    const { token, userAgent } = await accessToken();
    const cutoff = cutoffFor(config);
    const byUrl = new Map<string, Signal>();
    let failed = 0;

    for (const sub of subreddits) {
      for (const listing of [`new?limit=100`, `top?t=${timeWindow(config.lookback_days)}&limit=100`]) {
        try {
          const data = await fetchJson<RedditListing>(`https://oauth.reddit.com/r/${encodeURIComponent(sub)}/${listing}&raw_json=1`, {
            headers: { authorization: `Bearer ${token}`, "user-agent": userAgent },
          });
          for (const { data: p } of data.data.children) {
            if (p.stickied || p.created_utc * 1000 < cutoff) continue;
            const url = `https://www.reddit.com${p.permalink}`;
            byUrl.set(url, {
              source: "reddit",
              url,
              title: p.title,
              text: p.selftext ? truncate(p.selftext, 500) : undefined,
              engagement: p.score + 2 * p.num_comments,
              publishedAt: new Date(p.created_utc * 1000).toISOString(),
            });
          }
        } catch (err) {
          failed++;
          ctx?.warn(`r/${sub} (${listing.split("?")[0]}): ${err instanceof Error ? err.message : err}`);
        }
      }
    }
    if (failed === subreddits.length * 2) throw new Error("every Reddit request failed");
    return [...byUrl.values()];
  },
};
