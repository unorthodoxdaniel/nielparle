import { Readability } from "@mozilla/readability";
import { parseHTML } from "linkedom";
import robotsParser from "robots-parser";

export const USER_AGENT = "ContentRadar/0.1 (personal content research; +https://github.com)";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** fetch with timeout and one retry on network errors / 5xx / 429. */
export async function fetchRetry(url: string, init: RequestInit = {}, timeoutMs = 20_000, retries = 1): Promise<Response> {
  let lastErr: unknown;
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(url, {
        ...init,
        headers: { "user-agent": USER_AGENT, ...(init.headers as Record<string, string> | undefined) },
        signal: AbortSignal.timeout(timeoutMs),
      });
      if ((res.status >= 500 || res.status === 429) && attempt < retries) {
        await sleep(1000 * (attempt + 1));
        continue;
      }
      return res;
    } catch (err) {
      lastErr = err;
      if (attempt < retries) await sleep(1000 * (attempt + 1));
    }
  }
  throw lastErr instanceof Error ? lastErr : new Error(String(lastErr));
}

export async function fetchJson<T = unknown>(url: string, init: RequestInit = {}): Promise<T> {
  const res = await fetchRetry(url, init);
  if (!res.ok) throw new Error(`HTTP ${res.status} ${res.statusText} for ${new URL(url).origin}${new URL(url).pathname}`);
  return (await res.json()) as T;
}

export async function fetchText(url: string, init: RequestInit = {}): Promise<string> {
  const res = await fetchRetry(url, init);
  if (!res.ok) throw new Error(`HTTP ${res.status} ${res.statusText} for ${url}`);
  return res.text();
}

// ---- robots.txt
const robotsCache = new Map<string, ReturnType<typeof robotsParser> | null>();

/** 4xx on robots.txt = no restrictions; network error / 5xx = treat as disallowed (be conservative). */
export async function robotsAllowed(url: string): Promise<boolean> {
  const u = new URL(url);
  const robotsUrl = `${u.origin}/robots.txt`;
  if (!robotsCache.has(u.origin)) {
    try {
      const res = await fetchRetry(robotsUrl, {}, 10_000, 0);
      if (res.status >= 500) robotsCache.set(u.origin, null);
      else robotsCache.set(u.origin, res.ok ? robotsParser(robotsUrl, await res.text()) : robotsParser(robotsUrl, ""));
    } catch {
      robotsCache.set(u.origin, null);
    }
  }
  const robots = robotsCache.get(u.origin);
  if (robots === null || robots === undefined) return false;
  return robots.isAllowed(url, USER_AGENT) !== false;
}

export interface PageText {
  title: string;
  text: string;
}

/** Fetches a page (robots.txt respected) and extracts the main text. Returns null on any failure. */
export async function fetchPageText(url: string, maxChars: number): Promise<PageText | null> {
  try {
    if (!(await robotsAllowed(url))) return null;
    const res = await fetchRetry(url, { headers: { accept: "text/html,application/xhtml+xml" } }, 20_000, 0);
    if (!res.ok || !(res.headers.get("content-type") ?? "").includes("html")) return null;
    const html = (await res.text()).slice(0, 2_000_000);
    const { document } = parseHTML(html);
    const article = new Readability(document as unknown as Document).parse();
    const text = (article?.textContent ?? document.body?.textContent ?? "").replace(/\s+/g, " ").trim();
    if (text.length < 200) return null;
    return { title: (article?.title || document.title || url).trim(), text: text.slice(0, maxChars) };
  } catch {
    return null;
  }
}

export function stripHtml(s: string): string {
  return s.replace(/<[^>]*>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/\s+/g, " ").trim();
}

export const truncate = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
