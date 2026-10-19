import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { marked } from "marked";
import nodemailer from "nodemailer";
import { resolvePath, type Config } from "./config";
import { MIN_COHORT, performanceByIdea } from "./pipeline/score";
import type { IdeaRow, Store } from "./store";
import type { SourceFailure } from "./types";

export interface DigestInput {
  runId: number;
  newIds: number[];
  sourcesOk: string[];
  failures: SourceFailure[];
  inputTokens: number;
  outputTokens: number;
  estCostUsd: number;
  skippedLowDemand: number;
}

const CONF_RANK = { high: 2, medium: 1, low: 0 } as const;
const esc = (s: string) => s.replace(/([\\`*_[\]<>|])/g, "\\$1");
const oneLine = (i: IdeaRow) => `**#${i.id} ${esc(i.title)}** (${i.demand_score?.toFixed(1) ?? "?"}) — ${esc(i.description)}`;

export function buildDigest(store: Store, config: Config, d: DigestInput, date = new Date()): string {
  const ideas = store.allIdeas();
  const recentCutoff = Date.now() - 2 * config.lookback_days * 86_400_000;
  const live = ideas.filter((i) => i.status === "new" || i.status === "shortlisted");

  const picks = live
    .filter((i) => i.has_gap === 1 && i.angle && (i.demand_score ?? 0) >= config.min_demand_score && Date.parse(i.last_seen) >= recentCutoff)
    .sort((a, b) => (b.demand_score ?? 0) + 0.25 * CONF_RANK[b.confidence ?? "low"] - ((a.demand_score ?? 0) + 0.25 * CONF_RANK[a.confidence ?? "low"]))
    .slice(0, 3);
  const pickIds = new Set(picks.map((p) => p.id));

  const newOthers = d.newIds.map((id) => store.getIdea(id)!).filter((i) => i && !pickIds.has(i.id)).sort((a, b) => (b.demand_score ?? 0) - (a.demand_score ?? 0));
  const recurring = ideas.filter((i) => i.times_seen >= 2 && i.last_run_id === d.runId && i.status !== "parked").sort((a, b) => b.times_seen - a.times_seen).slice(0, 8);
  const noGap = live.filter((i) => i.has_gap === 0 && i.last_run_id === d.runId);

  const prev = store.previousRun(d.runId);
  const results = store.resultsSince(prev?.finished_at ?? null);
  const perf = performanceByIdea(store.allResults());

  const L: string[] = [];
  L.push(`# Content radar — ${date.toISOString().slice(0, 10)}`, "");
  L.push(`*${config.niche} · ${d.newIds.length} new ideas · ${d.sourcesOk.length} source${d.sourcesOk.length === 1 ? "" : "s"} OK${d.failures.length ? ` · ${d.failures.length} problem${d.failures.length === 1 ? "" : "s"}` : ""}*`, "");

  L.push("## Top picks", "");
  if (!picks.length) L.push("Nothing cleared the bar this week (score ≥ " + config.min_demand_score + " with a real gap).", "");
  picks.forEach((p, n) => {
    const links = store.signalsFor(p.id).slice(0, 3);
    L.push(`### ${n + 1}. ${esc(p.title)} — ${p.demand_score?.toFixed(1)}/5 · #${p.id}`, "");
    L.push(`> ${p.angle}`, "");
    L.push(`- **Test:** ${p.test_format}`, `- **Why you:** ${p.why_me}`, `- **Confidence:** ${p.confidence}`, `- **Demand:** ${p.score_reasoning}`);
    if (links.length) L.push(`- **Evidence:** ${links.map((s) => `[${esc(s.title.slice(0, 50))}](${s.url})`).join(" · ")}`);
    L.push("");
  });

  if (newOthers.length) L.push("## Other new ideas", "", ...newOthers.map((i) => `- ${oneLine(i)}${i.demand_score != null && i.demand_score < config.min_demand_score ? " *(below threshold, not analysed)*" : ""}`), "");
  if (noGap.length) L.push("## Checked, no clear gap", "", ...noGap.map((i) => `- #${i.id} ${esc(i.title)}: ${i.angle}`), "");
  if (recurring.length) L.push("## Keeps showing up", "", ...recurring.map((i) => `- ${oneLine(i)} — seen in ${i.times_seen} runs`), "");

  if (results.length) {
    L.push("## Results logged since last run", "");
    for (const r of results) {
      const idea = store.getIdea(r.idea_id);
      const p = perf.get(r.idea_id);
      const rel = p === undefined ? `not enough data yet to compare (needs ${MIN_COHORT} results of "${r.metric_name}")` : `${(2 ** p).toFixed(1)}× your typical`;
      L.push(`- #${r.idea_id} ${esc(idea?.title ?? "?")} — ${r.metric_value} ${r.metric_name}${r.platform ? ` on ${r.platform}` : ""}: ${rel}; predicted demand ${idea?.demand_score?.toFixed(1) ?? "?"}/5`);
    }
    L.push("");
  }

  if (d.failures.length) L.push("## Sources that failed", "", ...d.failures.map((f) => `- **${f.source}**: ${esc(f.error)}`), "");
  L.push("---", `*Run #${d.runId} · ${d.skippedLowDemand} idea(s) below demand threshold · ${d.inputTokens.toLocaleString()} in / ${d.outputTokens.toLocaleString()} out tokens${d.estCostUsd ? ` · ≈ $${d.estCostUsd.toFixed(3)}` : ""}*`);
  return L.join("\n");
}

export function writeReport(config: Config, markdown: string, date = new Date()): string {
  const dir = resolvePath(config, config.storage.reports_dir);
  mkdirSync(dir, { recursive: true });
  const path = join(dir, `${date.toISOString().slice(0, 10)}.md`);
  writeFileSync(path, markdown);
  return path;
}

export async function sendDigest(config: Config, markdown: string, date = new Date()): Promise<"sent" | "skipped"> {
  const to = config.digest.email_to;
  if (!to) return "skipped";
  const subject = `Content radar — ${date.toISOString().slice(0, 10)}`;
  const html = await marked.parse(markdown);

  if (config.digest.provider === "resend") {
    const key = process.env.RESEND_API_KEY;
    if (!key) throw new Error("RESEND_API_KEY is not set");
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { authorization: `Bearer ${key}`, "content-type": "application/json" },
      body: JSON.stringify({ from: config.digest.email_from, to: [to], subject, html, text: markdown }),
    });
    if (!res.ok) throw new Error(`Resend HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);
  } else {
    const url = process.env.SMTP_URL;
    if (!url) throw new Error("SMTP_URL is not set");
    await nodemailer.createTransport(url).sendMail({ from: config.digest.email_from, to, subject, html, text: markdown });
  }
  return "sent";
}
