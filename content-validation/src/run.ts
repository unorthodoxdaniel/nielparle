import "dotenv/config";
import { parseArgs } from "node:util";
import { loadConfig, resolvePath, type Config } from "./config";
import { buildDigest, sendDigest, writeReport } from "./digest";
import { writeDashboard } from "./dashboard";
import { exportCsv, syncSheets } from "./export";
import { estimateCostUsd, getUsage, resetUsage } from "./llm";
import { generateAngle } from "./pipeline/angle";
import { clusterSignals } from "./pipeline/cluster";
import { competitiveScan } from "./pipeline/competitive";
import { discover, type DiscoverResult } from "./pipeline/discover";
import { scoreIdea, performanceByIdea } from "./pipeline/score";
import type { Source } from "./sources";
import { Store } from "./store";

export interface RunOptions {
  dryRun?: boolean;
  /** Test hook: replaces the sources enabled in config. */
  sources?: Source[];
  log?: (msg: string) => void;
}

export async function runWeekly(config: Config, store: Store, opts: RunOptions = {}) {
  const log = opts.log ?? console.log;
  const dryRun = opts.dryRun ?? false;
  resetUsage();
  const runId = store.startRun();

  log("1/5 Discover");
  const found: DiscoverResult = await discover(config, opts.sources);
  const failures = [...found.failures];
  log(`  ${found.signals.length} problem-like signals (of ${found.rawCount} fetched)`);

  log("2/5 Cluster & dedupe");
  let newIds: number[] = [];
  let updatedIds: number[] = [];
  try {
    ({ newIds, updatedIds } = await clusterSignals(config, store, found.signals, runId));
  } catch (err) {
    failures.push({ source: "clustering", error: errMsg(err) });
    log(`  ✗ clustering failed: ${errMsg(err)}`);
  }
  log(`  ${newIds.length} new ideas, ${updatedIds.length} updated`);

  log("3/5 Demand score");
  const perf = performanceByIdea(store.allResults());
  const touched = [...new Set([...newIds, ...updatedIds])];
  for (const id of touched) {
    const idea = store.getIdea(id)!;
    const { score, reasoning } = scoreIdea(store, idea, perf);
    store.saveScore(id, score, reasoning);
  }

  // Also pick up qualifying ideas whose scan never completed (e.g. an earlier run failed mid-way).
  const refreshMs = config.competitor_refresh_days * 86_400_000;
  const candidates = store
    .allIdeas()
    .filter((i) => i.status !== "parked" && (i.demand_score ?? 0) >= config.min_demand_score)
    .filter((i) => !i.competitors_scanned_at || !i.angle || (touched.includes(i.id) && Date.now() - Date.parse(i.competitors_scanned_at) > refreshMs))
    .sort((a, b) => (b.demand_score ?? 0) - (a.demand_score ?? 0))
    .slice(0, config.max_ideas_per_run);
  const skippedLowDemand = touched.filter((id) => (store.getIdea(id)!.demand_score ?? 0) < config.min_demand_score).length;
  log(`  ${candidates.length} ideas qualify for analysis, ${skippedLowDemand} below threshold`);

  log("4/5 Competitive scan + angle");
  for (const idea of candidates) {
    try {
      const n = await competitiveScan(config, store, idea);
      await generateAngle(config, store, idea);
      log(`  ✓ #${idea.id} ${idea.title} (${n} competitors)`);
    } catch (err) {
      failures.push({ source: `analysis of idea #${idea.id}`, error: errMsg(err) });
      log(`  ✗ #${idea.id}: ${errMsg(err)}`);
    }
  }

  log("5/5 Digest");
  const usage = getUsage();
  const estCostUsd = estimateCostUsd(config.llm.input_price_per_mtok, config.llm.output_price_per_mtok);
  store.finishRun(runId, { sourcesOk: found.sourcesOk, sourcesFailed: failures, ideasNew: newIds.length, ideasUpdated: updatedIds.length, inputTokens: usage.input, outputTokens: usage.output, estCostUsd });
  const markdown = buildDigest(store, config, { runId, newIds, sourcesOk: found.sourcesOk, failures, inputTokens: usage.input, outputTokens: usage.output, estCostUsd, skippedLowDemand });

  if (dryRun) {
    log("\n--dry-run: nothing written or sent. Digest preview:\n");
    log(markdown);
    return { runId, markdown, failures };
  }

  const extra: string[] = [];
  const attempt = async (label: string, fn: () => Promise<string | void> | string | void) => {
    try {
      const out = await fn();
      log(`  ✓ ${label}${out ? `: ${out}` : ""}`);
    } catch (err) {
      extra.push(`${label}: ${errMsg(err)}`);
      log(`  ✗ ${label}: ${errMsg(err)}`);
    }
  };
  await attempt("CSV export", () => exportCsv(store, config));
  await attempt("Dashboard", () => writeDashboard(store, config));
  if (config.sheets.enabled) await attempt("Sheets sync", () => syncSheets(store, config));
  // email last so its own failure can still be recorded in the saved report
  const path = writeReport(config, markdown);
  log(`  ✓ report: ${path}`);
  await attempt("Email", async () => (await sendDigest(config, markdown)) === "sent" ? config.digest.email_to : "skipped (digest.email_to not set)");
  if (extra.length) {
    writeReport(config, markdown + "\n\n## Output problems\n\n" + extra.map((e) => `- ${e}`).join("\n"));
  }
  return { runId, markdown, failures };
}

const errMsg = (e: unknown) => (e instanceof Error ? e.message : String(e));

async function main() {
  const { values } = parseArgs({ options: { "dry-run": { type: "boolean" }, config: { type: "string" } } });
  const config = loadConfig(values.config);
  const store = Store.open(resolvePath(config, config.storage.db), values["dry-run"]);
  try {
    await runWeekly(config, store, { dryRun: values["dry-run"] });
  } finally {
    store.close();
  }
}

// only run when executed directly (so tests can import runWeekly)
if (process.argv[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) {
  main().catch((err) => {
    console.error(errMsg(err));
    process.exitCode = 1;
  });
}
