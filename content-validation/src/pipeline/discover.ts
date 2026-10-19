import type { Config } from "../config";
import { enabledSources, type Source } from "../sources";
import type { Signal, SourceFailure } from "../types";

const PROBLEM_PATTERNS: RegExp[] = [
  /\?/,
  /\bhow (do|can|to|should|would|come|does)\b/i,
  /\bany(one|body) (else|know|have|using|tried|got|out there)\b/i,
  /\bstruggl/i,
  /\bbest (way|practice|tool|approach|option)/i,
  /\bwhy (is|does|do|can't|won't|isn't|are)\b/i,
  /\b(can't|cannot|won't|doesn't|isn't working|not working|broken|stuck|frustrat|annoying|confus|nightmare|headache|overwhelm)/i,
  /\b(problem|issue|error|bug) (with|when|in)\b/i,
  /\b(should i|is it worth|recommend|alternatives? to|help (me|with|needed))\b/i,
  /\bwhat('s| is) the (best|difference|cheapest|easiest)\b/i,
];

export function isProblemLike(s: Signal, extra: RegExp[] = []): boolean {
  const hay = `${s.title} ${s.text ?? ""}`;
  return [...PROBLEM_PATTERNS, ...extra].some((re) => re.test(hay));
}

/** Round-robin across sources (each sorted by engagement) so one noisy source cannot crowd out the rest. */
export function balance(signals: Signal[], max: number): Signal[] {
  const bySource = new Map<string, Signal[]>();
  for (const s of signals) bySource.set(s.source, [...(bySource.get(s.source) ?? []), s]);
  const queues = [...bySource.values()].map((q) => q.sort((a, b) => (b.engagement ?? 0) - (a.engagement ?? 0)));
  const out: Signal[] = [];
  while (out.length < max && queues.some((q) => q.length)) {
    for (const q of queues) {
      const next = q.shift();
      if (next && out.length < max) out.push(next);
    }
  }
  return out;
}

export interface DiscoverResult {
  signals: Signal[];
  sourcesOk: string[];
  failures: SourceFailure[];
  rawCount: number;
}

export async function discover(config: Config, sources: Source[] = enabledSources(config)): Promise<DiscoverResult> {
  const extra = config.discover.extra_patterns.map((p) => new RegExp(p, "i"));
  const cutoff = Date.now() - config.lookback_days * 86_400_000;
  const failures: SourceFailure[] = [];
  const sourcesOk: string[] = [];

  const settled = await Promise.all(
    sources.map(async (source) => {
      const warnings: string[] = [];
      try {
        const signals = await source.fetchSignals(config, { warn: (m) => warnings.push(m) });
        sourcesOk.push(source.name);
        console.log(`  ✓ ${source.name}: ${signals.length} signals${warnings.length ? ` (${warnings.length} warnings)` : ""}`);
        return signals;
      } catch (err) {
        console.warn(`  ✗ ${source.name}: ${err instanceof Error ? err.message : err}`);
        failures.push({ source: source.name, error: err instanceof Error ? err.message : String(err) });
        return [] as Signal[];
      } finally {
        for (const w of warnings) failures.push({ source: `${source.name} (partial)`, error: w });
      }
    }),
  );

  const byUrl = new Map<string, Signal>();
  for (const s of settled.flat()) {
    if (s.publishedAt && Date.parse(s.publishedAt) < cutoff) continue;
    const unfiltered = s.source === "autocomplete" || s.source === "rss:nofilter";
    if (!unfiltered && !isProblemLike(s, extra)) continue;
    const kept = s.source === "rss:nofilter" ? { ...s, source: "rss" } : s;
    if (!byUrl.has(kept.url)) byUrl.set(kept.url, kept);
  }
  return { signals: [...byUrl.values()], sourcesOk, failures, rawCount: settled.flat().length };
}
