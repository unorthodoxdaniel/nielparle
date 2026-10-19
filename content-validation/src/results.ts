import "dotenv/config";
import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { loadConfig, resolvePath } from "./config";
import { parseCsv } from "./export";
import { Store } from "./store";
import { IDEA_STATUSES, type IdeaStatus } from "./types";

const USAGE = `Log test results against ideas.

  npm run result -- --idea 12 --url <link> --metric saves --value 42 [--platform x] [--published 2026-10-20] [--notes "..."]
  npm run result -- --csv results.csv        columns: idea,url,platform,published_at,metric,value,notes
  npm run result -- --idea 12 --status won   set status: ${IDEA_STATUSES.join(" | ")}

Any of these also accept --config <path>.`;

function main() {
  const { values: v } = parseArgs({
    options: {
      idea: { type: "string" }, url: { type: "string" }, metric: { type: "string" }, value: { type: "string" },
      platform: { type: "string" }, published: { type: "string" }, notes: { type: "string" },
      csv: { type: "string" }, status: { type: "string" }, config: { type: "string" }, help: { type: "boolean" },
    },
  });
  if (v.help || (!v.csv && !v.idea)) return console.log(USAGE);

  const config = loadConfig(v.config);
  const store = Store.open(resolvePath(config, config.storage.db));
  try {
    const requireIdea = (raw: string | undefined) => {
      const id = Number(raw);
      const idea = Number.isInteger(id) ? store.getIdea(id) : undefined;
      if (!idea) throw new Error(`No idea with id "${raw}"`);
      return idea;
    };

    if (v.csv) {
      const [head, ...rows] = parseCsv(readFileSync(v.csv, "utf8"));
      const col = (name: string) => head.map((h) => h.trim().toLowerCase()).indexOf(name);
      const need = ["idea", "metric", "value"].filter((c) => col(c) === -1);
      if (need.length) throw new Error(`CSV is missing column(s): ${need.join(", ")}`);
      let ok = 0;
      const tx = store.db.transaction(() => {
        rows.forEach((r, n) => {
          const get = (c: string) => (col(c) === -1 ? undefined : r[col(c)]?.trim() || undefined);
          const value = Number(get("value"));
          if (Number.isNaN(value)) throw new Error(`row ${n + 2}: value "${get("value")}" is not a number`);
          store.addResult({ ideaId: requireIdea(get("idea")).id, testUrl: get("url"), platform: get("platform"), publishedAt: get("published_at"), metricName: get("metric")!, metricValue: value, notes: get("notes") });
          ok++;
        });
      });
      tx(); // all-or-nothing: a bad row rejects the whole file
      console.log(`Logged ${ok} result(s) from ${v.csv}.`);
      return;
    }

    const idea = requireIdea(v.idea);
    if (v.status) {
      if (!IDEA_STATUSES.includes(v.status as IdeaStatus)) throw new Error(`status must be one of ${IDEA_STATUSES.join(", ")}`);
      store.setStatus(idea.id, v.status as IdeaStatus);
      console.log(`#${idea.id} "${idea.title}" → ${v.status}`);
    }
    if (v.metric || v.value) {
      const value = Number(v.value);
      if (!v.metric || v.value === undefined || Number.isNaN(value)) throw new Error("--metric and a numeric --value are both required");
      store.addResult({ ideaId: idea.id, testUrl: v.url, platform: v.platform, publishedAt: v.published, metricName: v.metric, metricValue: value, notes: v.notes });
      console.log(`Logged ${value} ${v.metric} for #${idea.id} "${idea.title}" (predicted demand ${idea.demand_score ?? "?"}/5).`);
    }
  } finally {
    store.close();
  }
}

try {
  main();
} catch (err) {
  console.error(err instanceof Error ? err.message : err);
  process.exitCode = 1;
}
