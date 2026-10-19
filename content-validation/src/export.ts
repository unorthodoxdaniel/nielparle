import { writeFileSync } from "node:fs";
import { createSign } from "node:crypto";
import { resolvePath, type Config } from "./config";
import { fetchRetry } from "./http";
import type { Store } from "./store";

const HEADER = ["id", "title", "status", "demand_score", "confidence", "angle", "test_format", "times_seen", "first_seen", "last_seen", "description", "why_me", "score_reasoning", "evidence", "results"];

export function trackerRows(store: Store): string[][] {
  const results = store.allResults();
  return [
    HEADER,
    ...store.allIdeas().map((i) => [
      String(i.id), i.title, i.status, i.demand_score?.toString() ?? "", i.confidence ?? "", i.angle ?? "", i.test_format ?? "",
      String(i.times_seen), i.first_seen.slice(0, 10), i.last_seen.slice(0, 10), i.description, i.why_me ?? "", i.score_reasoning ?? "",
      store.signalsFor(i.id).slice(0, 3).map((s) => s.url).join(" "),
      results.filter((r) => r.idea_id === i.id).map((r) => `${r.metric_value} ${r.metric_name}`).join("; "),
    ]),
  ];
}

const csvCell = (v: string) => (/[",\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);

export function exportCsv(store: Store, config: Config): string {
  const path = resolvePath(config, config.storage.csv);
  writeFileSync(path, trackerRows(store).map((r) => r.map(csvCell).join(",")).join("\n") + "\n");
  return path;
}

/** Minimal CSV parser (quotes, escaped quotes, newlines in cells) for the batch results import. */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); cell = "";
      if (row.some((x) => x !== "")) rows.push(row);
      row = [];
    } else cell += c;
  }
  row.push(cell);
  if (row.some((x) => x !== "")) rows.push(row);
  return rows;
}

// ---- Google Sheets (optional): service-account JWT, no SDK
const b64url = (b: Buffer | string) => Buffer.from(b).toString("base64url");

async function sheetsToken(sa: { client_email: string; private_key: string }): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  const head = b64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const claim = b64url(JSON.stringify({ iss: sa.client_email, scope: "https://www.googleapis.com/auth/spreadsheets", aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600 }));
  const sig = createSign("RSA-SHA256").update(`${head}.${claim}`).sign(sa.private_key);
  const res = await fetchRetry("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion: `${head}.${claim}.${b64url(sig)}` }),
  });
  if (!res.ok) throw new Error(`Google token HTTP ${res.status}`);
  return ((await res.json()) as { access_token: string }).access_token;
}

/** Overwrites the configured tab with the tracker. Share the sheet with the service account's email. */
export async function syncSheets(store: Store, config: Config): Promise<void> {
  const raw = process.env.GOOGLE_SERVICE_ACCOUNT_JSON;
  if (!raw) throw new Error("GOOGLE_SERVICE_ACCOUNT_JSON is not set");
  const token = await sheetsToken(JSON.parse(raw));
  const base = `https://sheets.googleapis.com/v4/spreadsheets/${config.sheets.spreadsheet_id}/values/${encodeURIComponent(config.sheets.tab)}`;
  const headers = { authorization: `Bearer ${token}`, "content-type": "application/json" };
  const clear = await fetchRetry(`${base}:clear`, { method: "POST", headers, body: "{}" });
  if (!clear.ok) throw new Error(`Sheets clear HTTP ${clear.status}: ${(await clear.text()).slice(0, 200)}`);
  const put = await fetchRetry(`${base}?valueInputOption=RAW`, { method: "PUT", headers, body: JSON.stringify({ values: trackerRows(store) }) });
  if (!put.ok) throw new Error(`Sheets update HTTP ${put.status}: ${(await put.text()).slice(0, 200)}`);
}
