import { z } from "zod";
import type { Config } from "../config";
import { askJson } from "../llm";
import { balance } from "./discover";
import type { Store } from "../store";
import type { Signal } from "../types";

const ClusterSchema = z.object({
  ideas: z.array(
    z.object({
      existing_idea_id: z.number().int().nullable(),
      title: z.string().min(3),
      description: z.string().min(3),
      search_query: z.string().min(3),
      signal_ids: z.array(z.number().int()).min(1),
    }),
  ),
});

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

export interface ClusterResult {
  newIds: number[];
  updatedIds: number[];
  considered: number;
}

/**
 * Groups new signals into candidate ideas and merges them into the tracker in one LLM call:
 * the model sees existing ideas and either points a group at one (evidence + times_seen bump)
 * or proposes a new idea. Signals whose URL is already stored are dropped first, so re-running
 * the same week neither re-spends tokens nor double counts.
 */
export async function clusterSignals(config: Config, store: Store, signals: Signal[], runId: number): Promise<ClusterResult> {
  const known = store.knownSignalUrls(signals.map((s) => s.url));
  const fresh = balance(signals.filter((s) => !known.has(s.url)), config.max_signals_for_clustering);
  if (!fresh.length) return { newIds: [], updatedIds: [], considered: 0 };

  const existing = store.allIdeas().filter((i) => i.status !== "parked").slice(-150);
  const user = [
    `Niche: ${config.niche}`,
    `Audience: ${config.audience}`,
    "",
    "Signals (questions/complaints from places the audience talks):",
    ...fresh.map((s, i) => `[${i}] (${s.source}${s.engagement != null ? `, engagement ${s.engagement}` : ""}) ${s.title}${s.text ? ` — ${s.text.slice(0, 200)}` : ""}`),
    "",
    "Existing ideas already in the tracker:",
    existing.length ? existing.map((i) => `#${i.id}: ${i.title} — ${i.description}`).join("\n") : "(none yet)",
    "",
    `Group the signals into content ideas for this niche. Rules:`,
    `- One idea = one underlying question or problem an audience member wants answered. Merge differently-worded versions.`,
    `- If a group is about the same thing as an existing idea, set existing_idea_id to its number; otherwise null.`,
    `- Ignore signals that are off-topic for the niche/audience, spam, or not a real question/problem (leave them out).`,
    `- A signal belongs to at most one idea. title: short, plain-language. description: one sentence. search_query: what someone would type into Google to find content on this.`,
    `- At most ${config.max_ideas_per_run} entries with existing_idea_id null; list the strongest first.`,
    `Reply: {"ideas":[{"existing_idea_id":number|null,"title":string,"description":string,"search_query":string,"signal_ids":number[]}]}`,
  ].join("\n");

  const out = await askJson(ClusterSchema, {
    system: "You turn raw community posts into deduplicated content ideas for a creator.",
    user,
    maxTokens: 4000,
  });

  const byTitle = new Map(store.allIdeas().map((i) => [norm(i.title), i.id]));
  const used = new Set<number>();
  const newIds: number[] = [];
  const updatedIds: number[] = [];
  let newCount = 0;

  for (const group of out.ideas) {
    const members = group.signal_ids.filter((n) => n >= 0 && n < fresh.length && !used.has(n));
    if (!members.length) continue;
    let ideaId: number | undefined = group.existing_idea_id != null && store.getIdea(group.existing_idea_id) ? group.existing_idea_id : byTitle.get(norm(group.title));
    const isNew = ideaId === undefined;
    if (isNew) {
      if (newCount >= config.max_ideas_per_run) continue;
      ideaId = store.insertIdea({ title: group.title, description: group.description, searchQuery: group.search_query }, runId);
      byTitle.set(norm(group.title), ideaId);
      newCount++;
    }
    members.forEach((n) => used.add(n));
    const added = store.attachSignals(ideaId!, members.map((n) => fresh[n]), runId);
    if (isNew) newIds.push(ideaId!);
    else if (added > 0) {
      store.bumpSeen(ideaId!, runId);
      if (!updatedIds.includes(ideaId!) && !newIds.includes(ideaId!)) updatedIds.push(ideaId!);
    }
  }
  return { newIds, updatedIds, considered: fresh.length };
}
