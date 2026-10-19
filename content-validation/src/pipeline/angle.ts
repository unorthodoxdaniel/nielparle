import { z } from "zod";
import type { Config } from "../config";
import { askJson } from "../llm";
import type { IdeaRow, Store } from "../store";

const AngleSchema = z.object({
  has_gap: z.boolean(),
  angle: z.string().min(5),
  why_me: z.string().min(3),
  test_format: z.string().min(3),
  confidence: z.enum(["low", "medium", "high"]),
});

const GOAL_METRICS = {
  leads: "metrics that signal buying intent (DMs, replies, link clicks, enquiries)",
  reach: "metrics that signal spread (impressions, shares, saves)",
  traffic: "metrics that signal visits (link clicks, site sessions)",
} as const;

export async function generateAngle(config: Config, store: Store, idea: IdeaRow) {
  const fresh = store.getIdea(idea.id)!;
  const competitors = store.competitorsFor(idea.id);
  const evidence = store.signalsFor(idea.id).slice(0, 6);

  const user = [
    `Creator positioning: ${config.positioning}`,
    `Audience: ${config.audience}`,
    `Goal: ${config.goal} (${GOAL_METRICS[config.goal]})`,
    "",
    `Idea: ${fresh.title} — ${fresh.description}`,
    "Audience evidence:",
    ...evidence.map((s) => `- (${s.source}) ${s.title}`),
    "",
    "Competitor summary:",
    fresh.competitor_summary ?? "(none)",
    "Competitor pieces:",
    competitors.length ? competitors.map((c) => `- ${c.title} [${c.format}, ${c.depth}, ${c.freshness}] covers: ${c.covers} | misses: ${c.misses}`).join("\n") : "(none fetched)",
    "",
    `Write one angle in the form "Everything on X is Y, nobody does Z." grounded ONLY in the competitor data above.`,
    `If the data shows no real gap (or there is no competitor data to judge from), set has_gap=false, start angle with "No clear gap:" and explain briefly; do not invent a gap, and use confidence "low" when evidence is thin.`,
    `why_me: how this fits the creator's positioning, honestly (say so if it does not). test_format: the smallest version worth testing (thread, short post, 60s video...), suited to the goal.`,
    `Reply: {"has_gap":boolean,"angle":string,"why_me":string,"test_format":string,"confidence":"low"|"medium"|"high"}`,
  ].join("\n");

  const out = await askJson(AngleSchema, { system: "You find content angles that are differentiated and honest.", user, maxTokens: 1200 });
  store.saveAngle(idea.id, { angle: out.angle, whyMe: out.why_me, testFormat: out.test_format, confidence: out.confidence, hasGap: out.has_gap });
  return out;
}
