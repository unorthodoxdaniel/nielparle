import type { Config } from "../config";
import { fetchJson } from "../http";

export interface SearchResult {
  url: string;
  title: string;
  snippet?: string;
}

const hostOf = (url: string) => new URL(url).hostname.replace(/^www\./, "");
export const isExcluded = (url: string, excluded: string[]) => {
  const h = hostOf(url);
  return excluded.some((d) => h === d || h.endsWith(`.${d}`));
};

/** Web search through the configured provider. Key in SEARCH_API_KEY. */
export async function searchWeb(config: Config, query: string, count: number): Promise<SearchResult[]> {
  const key = process.env.SEARCH_API_KEY;
  if (!key) throw new Error("SEARCH_API_KEY is not set");
  let results: SearchResult[];

  switch (config.search.provider) {
    case "brave": {
      const data = await fetchJson<{ web?: { results?: { url: string; title: string; description?: string }[] } }>(
        `https://api.search.brave.com/res/v1/web/search?${new URLSearchParams({ q: query, count: String(Math.min(count, 20)) })}`,
        { headers: { "x-subscription-token": key, accept: "application/json" } },
      );
      results = (data.web?.results ?? []).map((r) => ({ url: r.url, title: r.title, snippet: r.description }));
      break;
    }
    case "serper": {
      const data = await fetchJson<{ organic?: { link: string; title: string; snippet?: string }[] }>("https://google.serper.dev/search", {
        method: "POST",
        headers: { "x-api-key": key, "content-type": "application/json" },
        body: JSON.stringify({ q: query, num: count }),
      });
      results = (data.organic ?? []).map((r) => ({ url: r.link, title: r.title, snippet: r.snippet }));
      break;
    }
    case "tavily": {
      const data = await fetchJson<{ results?: { url: string; title: string; content?: string }[] }>("https://api.tavily.com/search", {
        method: "POST",
        headers: { authorization: `Bearer ${key}`, "content-type": "application/json" },
        body: JSON.stringify({ query, max_results: count }),
      });
      results = (data.results ?? []).map((r) => ({ url: r.url, title: r.title, snippet: r.content }));
      break;
    }
  }
  return results.filter((r) => !isExcluded(r.url, config.search.exclude_domains));
}
