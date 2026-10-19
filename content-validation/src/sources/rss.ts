import { XMLParser } from "fast-xml-parser";
import { fetchText, stripHtml, truncate } from "../http";
import type { Signal } from "../types";
import type { Source } from "./types";
import { cutoffFor } from "./types";

const parser = new XMLParser({ ignoreAttributes: false, attributeNamePrefix: "@_", textNodeName: "#text" });

const arr = <T>(v: T | T[] | undefined): T[] => (v === undefined ? [] : Array.isArray(v) ? v : [v]);
const txt = (v: unknown): string => {
  if (v == null) return "";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (typeof v === "object" && "#text" in v) return String((v as Record<string, unknown>)["#text"]);
  return "";
};

function atomLink(link: unknown): string {
  const links = arr(link as Record<string, string> | string | (Record<string, string> | string)[] | undefined);
  const alt = links.find((l) => typeof l === "object" && (!l["@_rel"] || l["@_rel"] === "alternate")) ?? links[0];
  return typeof alt === "string" ? alt : alt?.["@_href"] ?? "";
}

export function parseFeed(xml: string): { title: string; url: string; text: string; date?: string }[] {
  const doc = parser.parse(xml);
  const items: any[] = doc?.rss?.channel ? arr(doc.rss.channel.item) : arr(doc?.feed?.entry);
  return items
    .map((it) => {
      const url = doc.rss ? txt(it.link) || txt(it.guid) : atomLink(it.link);
      const date = txt(it.pubDate) || txt(it.published) || txt(it.updated) || txt(it["dc:date"]);
      return {
        title: stripHtml(txt(it.title)),
        url: url.trim(),
        text: stripHtml(txt(it.description) || txt(it.summary) || txt(it["content:encoded"]) || txt(it.content)),
        date: date || undefined,
      };
    })
    .filter((i) => i.title && i.url);
}

/** Competitor blogs and any forum with an RSS/Atom feed. No engagement data in feeds. */
export const rss: Source = {
  name: "rss",
  async fetchSignals(config, ctx) {
    const { feeds } = config.sources.rss;
    const cutoff = cutoffFor(config);
    const out: Signal[] = [];
    let failed = 0;
    for (const feed of feeds) {
      try {
        for (const item of parseFeed(await fetchText(feed.url, { headers: { accept: "application/rss+xml, application/atom+xml, text/xml" } }))) {
          const t = item.date ? Date.parse(item.date) : NaN;
          if (!Number.isNaN(t) && t < cutoff) continue;
          out.push({
            source: feed.filter ? "rss" : "rss:nofilter",
            url: item.url,
            title: item.title,
            text: item.text ? truncate(item.text, 500) : undefined,
            publishedAt: Number.isNaN(t) ? undefined : new Date(t).toISOString(),
          });
        }
      } catch (err) {
        failed++;
        ctx?.warn(`${feed.url}: ${err instanceof Error ? err.message : err}`);
      }
    }
    if (feeds.length && failed === feeds.length) throw new Error("every feed failed");
    return out;
  },
};
