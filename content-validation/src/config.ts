import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { parse } from "yaml";
import { z } from "zod";

const enabled = z.boolean().default(false);

const DEFAULT_EXCLUDED_DOMAINS = [
  "reddit.com", "quora.com", "stackoverflow.com", "stackexchange.com", "news.ycombinator.com",
  "twitter.com", "x.com", "facebook.com", "linkedin.com", "pinterest.com", "youtube.com",
  "forum.webflow.com", "discord.com",
];

const feed = z.union([
  z.string().url().transform((url) => ({ url, filter: true })),
  z.object({ url: z.string().url(), filter: z.boolean().default(true) }),
]);

export const ConfigSchema = z.object({
  niche: z.string().min(1),
  positioning: z.string().min(1),
  audience: z.string().min(1),
  goal: z.enum(["leads", "reach", "traffic"]).default("leads"),

  lookback_days: z.number().int().positive().default(7),
  min_demand_score: z.number().min(1).max(5).default(3),
  competitors_per_idea: z.number().int().positive().default(6),
  max_ideas_per_run: z.number().int().positive().default(15),
  max_signals_for_clustering: z.number().int().positive().default(120),
  competitor_refresh_days: z.number().int().nonnegative().default(30),

  sources: z.object({
    reddit: z.object({ enabled, subreddits: z.array(z.string()).default([]) }).prefault({}),
    hackernews: z.object({ enabled, keywords: z.array(z.string()).default([]) }).prefault({}),
    rss: z.object({ enabled, feeds: z.array(feed).default([]) }).prefault({}),
    autocomplete: z.object({
      enabled,
      seed_terms: z.array(z.string()).default([]),
      engines: z.array(z.enum(["google", "youtube"])).default(["google"]),
    }).prefault({}),
    youtube: z.object({ enabled, seed_terms: z.array(z.string()).default([]) }).prefault({}),
  }).prefault({}),

  discover: z.object({ extra_patterns: z.array(z.string()).default([]) }).prefault({}),

  search: z.object({
    provider: z.enum(["brave", "serper", "tavily"]).default("brave"),
    exclude_domains: z.array(z.string()).default(DEFAULT_EXCLUDED_DOMAINS),
  }).prefault({}),

  llm: z.object({
    max_page_chars: z.number().int().positive().default(4000),
    input_price_per_mtok: z.number().nonnegative().default(0),
    output_price_per_mtok: z.number().nonnegative().default(0),
  }).prefault({}),

  digest: z.object({
    email_to: z.string().optional(),
    email_from: z.string().default("Content Radar <onboarding@resend.dev>"),
    provider: z.enum(["resend", "smtp"]).default("resend"),
  }).prefault({}),

  sheets: z.object({
    enabled,
    spreadsheet_id: z.string().default(""),
    tab: z.string().default("Tracker"),
  }).prefault({}),

  storage: z.object({
    db: z.string().default("data/tracker.db"),
    csv: z.string().default("tracker.csv"),
    dashboard: z.string().default("dashboard.html"),
    reports_dir: z.string().default("reports"),
  }).prefault({}),
});

export type Config = z.infer<typeof ConfigSchema> & { baseDir: string };

export function parseConfig(raw: unknown, baseDir: string): Config {
  const result = ConfigSchema.safeParse(raw);
  if (!result.success) {
    const issues = result.error.issues.map((i) => `  - ${i.path.join(".") || "(root)"}: ${i.message}`).join("\n");
    throw new Error(`Invalid config.yaml:\n${issues}`);
  }
  const c = result.data;
  if (c.sheets.enabled && !c.sheets.spreadsheet_id) throw new Error("Invalid config.yaml: sheets.enabled needs sheets.spreadsheet_id");
  return { ...c, baseDir };
}

export function loadConfig(path = process.env.CONFIG_PATH ?? "config.yaml"): Config {
  const abs = resolve(path);
  return parseConfig(parse(readFileSync(abs, "utf8")), dirname(abs));
}

export const resolvePath = (config: Config, p: string) => resolve(config.baseDir, p);
