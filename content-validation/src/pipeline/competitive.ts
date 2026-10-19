import { z } from "zod";
import type { Config } from "../config";
import { fetchPageText } from "../http";
import { askJson } from "../llm";
import { searchWeb } from "../sources/search";
import type { IdeaRow, Store } from "../store";

const Analysis = z.object({
  pieces: z.array(
    z.object({
      index: z.number().int(),
      format: z.string(),
      depth: z.enum(["shallow", "medium", "deep"]),
      freshness: z.string(),
      covers: z.string(),
      misses: z.string(),
    }),
  ),
  summary: z.object({
    common_approach: z.string(),
    gaps: z.array(z.string()),
    outdated: z.array(z.string()),
  }),
});

export type CompetitorSummary = z.infer<typeof Analysis>["summary"] | { note: string };

/** Search -> fetch (robots.txt respected) -> one LLM call over all pages -> competitors table + idea summary. */
export async function competitiveScan(config: Config, store: Store, idea: IdeaRow): Promise<number> {
  const want = config.competitors_per_idea;
  const found = await searchWeb(config, idea.search_query || idea.title, want * 2);

  const seen = new Set<string>();
  const pages: { url: string; searchTitle: string; title: string; text: string }[] = [];
  for (const r of found) {
    if (pages.length >= want) break;
    const key = r.url.replace(/[#?].*$/, "").replace(/\/$/, "");
    if (seen.has(key)) continue;
    seen.add(key);
    const page = await fetchPageText(r.url, config.llm.max_page_chars);
    if (page) pages.push({ url: r.url, searchTitle: r.title, title: page.title, text: page.text });
  }

  if (!pages.length) {
    store.saveCompetitors(idea.id, [], JSON.stringify({ note: "No competitor pages could be fetched (search returned nothing usable, or pages blocked robots.txt)." }));
    return 0;
  }

  const user = [
    `Topic: ${idea.title} — ${idea.description}`,
    `Today: ${new Date().toISOString().slice(0, 10)}`,
    "",
    "Existing content on this topic (extracted text, possibly truncated):",
    ...pages.map((p, i) => `--- [${i}] ${p.title} (${p.url})\n${p.text}`),
    "",
    "For each piece give: format (e.g. blog post, video transcript, docs, listicle, tutorial), depth (shallow|medium|deep), freshness (apparent date or 'unknown'), covers (one sentence), misses (one sentence; what a reader still needs).",
    "Then summarise across all pieces: common_approach (one sentence), gaps (what nobody covers well), outdated (parts that look stale).",
    "Be specific and only claim what the text supports.",
    `Reply: {"pieces":[{"index":number,"format":string,"depth":"shallow"|"medium"|"deep","freshness":string,"covers":string,"misses":string}],"summary":{"common_approach":string,"gaps":string[],"outdated":string[]}}`,
  ].join("\n");

  const out = await askJson(Analysis, { system: "You are a careful content strategist analysing competing articles.", user, maxTokens: 3000 });
  const rows = out.pieces
    .filter((p) => p.index >= 0 && p.index < pages.length)
    .map((p) => ({ url: pages[p.index].url, title: pages[p.index].title, format: p.format, depth: p.depth, freshness: p.freshness, covers: p.covers, misses: p.misses }));
  store.saveCompetitors(idea.id, rows, JSON.stringify(out.summary));
  return rows.length;
}
