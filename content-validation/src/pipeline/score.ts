import type { IdeaRow, ResultRow, Store } from "../store";

const STOP = new Set("the and for with how what why can you your about from that this are not does have need into when they them any".split(" "));
const tokens = (s: string) => new Set(s.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !STOP.has(w)));

function jaccard(a: Set<string>, b: Set<string>): number {
  if (!a.size || !b.size) return 0;
  let inter = 0;
  for (const t of a) if (b.has(t)) inter++;
  return inter / (a.size + b.size - inter);
}

const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

export const MIN_COHORT = 3;

/**
 * How each tested idea performed relative to the typical result for the same metric, as log2
 * (0 = typical, +1 = twice typical, -1 = half). Needs at least MIN_COHORT results of that metric.
 */
export function performanceByIdea(results: ResultRow[]): Map<number, number> {
  const cohorts = new Map<string, ResultRow[]>();
  for (const r of results) cohorts.set(r.metric_name.toLowerCase(), [...(cohorts.get(r.metric_name.toLowerCase()) ?? []), r]);
  const logs = new Map<number, number[]>();
  for (const rows of cohorts.values()) {
    if (rows.length < MIN_COHORT) continue;
    const m = median(rows.map((r) => r.metric_value));
    if (m <= 0) continue;
    for (const r of rows) logs.set(r.idea_id, [...(logs.get(r.idea_id) ?? []), Math.log2(Math.max(r.metric_value, 0.01) / m)]);
  }
  return new Map([...logs].map(([id, xs]) => [id, xs.reduce((a, b) => a + b, 0) / xs.length]));
}

const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));

/**
 * Demand score 1-5, deterministic so it is cheap and explainable. Points: breadth of signals,
 * number of sources, engagement (log scale), autocomplete presence, recurrence across runs,
 * plus up to +-0.75 from how similar past ideas actually performed once results exist.
 */
export function scoreIdea(store: Store, idea: IdeaRow, perf = performanceByIdea(store.allResults())): { score: number; reasoning: string } {
  const signals = store.signalsFor(idea.id);
  const ac = signals.filter((s) => s.source === "autocomplete").length;
  const real = signals.filter((s) => s.source !== "autocomplete");
  const sources = [...new Set(real.map((s) => s.source))];
  const engagement = real.reduce((n, s) => n + (s.engagement ?? 0), 0);

  const parts = {
    signals: Math.min(1.5, 0.5 * Math.log2(1 + real.length)),
    sources: Math.min(0.75, 0.375 * Math.max(0, sources.length - 1)),
    engagement: Math.min(1.25, 0.4 * Math.log10(1 + engagement)),
    autocomplete: Math.min(1, 0.5 * ac),
    recurrence: Math.min(1, 0.5 * (idea.times_seen - 1)),
  };

  // History: similar ideas that have measured results (excluding this idea itself).
  const mine = tokens(`${idea.title} ${idea.description}`);
  let wSum = 0;
  let wLog = 0;
  const similar: string[] = [];
  for (const other of store.allIdeas()) {
    const p = perf.get(other.id);
    if (other.id === idea.id || p === undefined) continue;
    const sim = jaccard(mine, tokens(`${other.title} ${other.description}`));
    if (sim < 0.25) continue;
    wSum += sim;
    wLog += sim * p;
    similar.push(`#${other.id}`);
  }
  const history = wSum ? clamp(wLog / wSum, -1, 1) * 0.75 : 0;

  const raw = 1 + Object.values(parts).reduce((a, b) => a + b, 0) + history;
  const score = Math.round(clamp(raw, 1, 5) * 10) / 10;

  const bits = [
    `${real.length} signal${real.length === 1 ? "" : "s"} from ${sources.length || 0} source${sources.length === 1 ? "" : "s"}${sources.length ? ` (${sources.join(", ")})` : ""}`,
    engagement ? `total engagement ${Math.round(engagement)}` : "no engagement data",
    ac ? `${ac} autocomplete suggestion${ac === 1 ? "" : "s"}` : "not in autocomplete",
    idea.times_seen > 1 ? `seen in ${idea.times_seen} runs` : "first sighting",
  ];
  if (history) bits.push(`${history > 0 ? "+" : ""}${history.toFixed(1)} from similar past ideas (${similar.join(", ")})`);
  return { score, reasoning: bits.join("; ") };
}
