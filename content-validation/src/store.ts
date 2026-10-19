import Database from "better-sqlite3";
import { existsSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import type { IdeaStatus, Signal, SourceFailure } from "./types";

export interface IdeaRow {
  id: number;
  title: string;
  description: string;
  search_query: string | null;
  status: IdeaStatus;
  demand_score: number | null;
  score_reasoning: string | null;
  angle: string | null;
  why_me: string | null;
  test_format: string | null;
  confidence: "low" | "medium" | "high" | null;
  has_gap: number | null;
  competitor_summary: string | null;
  competitors_scanned_at: string | null;
  times_seen: number;
  first_seen: string;
  last_seen: string;
  last_run_id: number | null;
}

export interface SignalRow {
  id: number;
  idea_id: number;
  source: string;
  url: string;
  title: string;
  engagement: number | null;
  published_at: string | null;
  run_id: number | null;
}

export interface CompetitorRow {
  id: number;
  idea_id: number;
  url: string;
  title: string | null;
  format: string | null;
  depth: string | null;
  freshness: string | null;
  covers: string | null;
  misses: string | null;
}

export interface ResultRow {
  id: number;
  idea_id: number;
  test_url: string | null;
  platform: string | null;
  published_at: string | null;
  metric_name: string;
  metric_value: number;
  notes: string | null;
  logged_at: string;
}

export interface RunRow {
  id: number;
  started_at: string;
  finished_at: string | null;
  sources_ok: string | null;
  sources_failed: string | null;
  ideas_new: number;
  ideas_updated: number;
  input_tokens: number;
  output_tokens: number;
  est_cost_usd: number;
}

const SCHEMA = `
CREATE TABLE IF NOT EXISTS ideas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  search_query TEXT,
  status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','shortlisted','testing','won','parked')),
  demand_score REAL,
  score_reasoning TEXT,
  angle TEXT,
  why_me TEXT,
  test_format TEXT,
  confidence TEXT CHECK (confidence IN ('low','medium','high')),
  has_gap INTEGER,
  competitor_summary TEXT,
  competitors_scanned_at TEXT,
  times_seen INTEGER NOT NULL DEFAULT 1,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  last_run_id INTEGER
);
CREATE TABLE IF NOT EXISTS signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  idea_id INTEGER NOT NULL REFERENCES ideas(id),
  source TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  engagement REAL,
  published_at TEXT,
  run_id INTEGER
);
CREATE INDEX IF NOT EXISTS signals_idea ON signals(idea_id);
CREATE TABLE IF NOT EXISTS competitors (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  idea_id INTEGER NOT NULL REFERENCES ideas(id),
  url TEXT NOT NULL,
  title TEXT, format TEXT, depth TEXT, freshness TEXT, covers TEXT, misses TEXT
);
CREATE TABLE IF NOT EXISTS results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  idea_id INTEGER NOT NULL REFERENCES ideas(id),
  test_url TEXT, platform TEXT, published_at TEXT,
  metric_name TEXT NOT NULL,
  metric_value REAL NOT NULL,
  notes TEXT,
  logged_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  sources_ok TEXT,
  sources_failed TEXT,
  ideas_new INTEGER NOT NULL DEFAULT 0,
  ideas_updated INTEGER NOT NULL DEFAULT 0,
  input_tokens INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0,
  est_cost_usd REAL NOT NULL DEFAULT 0
);
`;

export class Store {
  constructor(readonly db: Database.Database) {
    db.pragma("foreign_keys = ON");
    db.exec(SCHEMA);
  }

  /**
   * Opens the tracker DB. In dry-run mode the file (if any) is loaded into memory and
   * never written back, so the whole pipeline can run without touching disk.
   */
  static open(path: string, dryRun = false): Store {
    if (dryRun) {
      if (!existsSync(path)) return new Store(new Database(":memory:"));
      const src = new Database(path, { readonly: true, fileMustExist: true });
      const copy = new Database(src.serialize());
      src.close();
      return new Store(copy);
    }
    mkdirSync(dirname(path), { recursive: true });
    return new Store(new Database(path));
  }

  close() {
    this.db.close();
  }

  // ---- runs
  startRun(): number {
    return Number(this.db.prepare("INSERT INTO runs (started_at) VALUES (?)").run(new Date().toISOString()).lastInsertRowid);
  }

  finishRun(
    id: number,
    d: { sourcesOk: string[]; sourcesFailed: SourceFailure[]; ideasNew: number; ideasUpdated: number; inputTokens: number; outputTokens: number; estCostUsd: number },
  ) {
    this.db
      .prepare(
        "UPDATE runs SET finished_at=?, sources_ok=?, sources_failed=?, ideas_new=?, ideas_updated=?, input_tokens=?, output_tokens=?, est_cost_usd=? WHERE id=?",
      )
      .run(new Date().toISOString(), JSON.stringify(d.sourcesOk), JSON.stringify(d.sourcesFailed), d.ideasNew, d.ideasUpdated, d.inputTokens, d.outputTokens, d.estCostUsd, id);
  }

  previousRun(currentId: number): RunRow | undefined {
    return this.db.prepare("SELECT * FROM runs WHERE id < ? AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").get(currentId) as RunRow | undefined;
  }

  // ---- ideas & signals
  knownSignalUrls(urls: string[]): Set<string> {
    const stmt = this.db.prepare("SELECT 1 FROM signals WHERE url = ?");
    return new Set(urls.filter((u) => stmt.get(u)));
  }

  allIdeas(): IdeaRow[] {
    return this.db.prepare("SELECT * FROM ideas ORDER BY id").all() as IdeaRow[];
  }

  getIdea(id: number): IdeaRow | undefined {
    return this.db.prepare("SELECT * FROM ideas WHERE id = ?").get(id) as IdeaRow | undefined;
  }

  insertIdea(i: { title: string; description: string; searchQuery?: string }, runId: number): number {
    const now = new Date().toISOString();
    return Number(
      this.db
        .prepare("INSERT INTO ideas (title, description, search_query, first_seen, last_seen, last_run_id) VALUES (?,?,?,?,?,?)")
        .run(i.title, i.description, i.searchQuery ?? null, now, now, runId).lastInsertRowid,
    );
  }

  /** Attaches signals as evidence. Returns how many were actually new (URL not stored before). */
  attachSignals(ideaId: number, signals: Signal[], runId: number): number {
    const stmt = this.db.prepare(
      "INSERT OR IGNORE INTO signals (idea_id, source, url, title, engagement, published_at, run_id) VALUES (?,?,?,?,?,?,?)",
    );
    let added = 0;
    for (const s of signals) added += stmt.run(ideaId, s.source, s.url, s.title, s.engagement ?? null, s.publishedAt ?? null, runId).changes;
    return added;
  }

  /** An existing idea got fresh evidence: count one more sighting (once per run). */
  bumpSeen(ideaId: number, runId: number) {
    this.db
      .prepare("UPDATE ideas SET times_seen = times_seen + CASE WHEN last_run_id = ? THEN 0 ELSE 1 END, last_seen = ?, last_run_id = ? WHERE id = ?")
      .run(runId, new Date().toISOString(), runId, ideaId);
  }

  signalsFor(ideaId: number): SignalRow[] {
    return this.db.prepare("SELECT * FROM signals WHERE idea_id = ? ORDER BY COALESCE(engagement,0) DESC").all(ideaId) as SignalRow[];
  }

  saveScore(ideaId: number, score: number, reasoning: string) {
    this.db.prepare("UPDATE ideas SET demand_score=?, score_reasoning=? WHERE id=?").run(score, reasoning, ideaId);
  }

  saveCompetitors(ideaId: number, rows: Omit<CompetitorRow, "id" | "idea_id">[], summary: string) {
    const tx = this.db.transaction(() => {
      this.db.prepare("DELETE FROM competitors WHERE idea_id = ?").run(ideaId);
      const ins = this.db.prepare("INSERT INTO competitors (idea_id,url,title,format,depth,freshness,covers,misses) VALUES (?,?,?,?,?,?,?,?)");
      for (const r of rows) ins.run(ideaId, r.url, r.title, r.format, r.depth, r.freshness, r.covers, r.misses);
      this.db.prepare("UPDATE ideas SET competitor_summary=?, competitors_scanned_at=? WHERE id=?").run(summary, new Date().toISOString(), ideaId);
    });
    tx();
  }

  competitorsFor(ideaId: number): CompetitorRow[] {
    return this.db.prepare("SELECT * FROM competitors WHERE idea_id = ?").all(ideaId) as CompetitorRow[];
  }

  saveAngle(ideaId: number, a: { angle: string; whyMe: string; testFormat: string; confidence: "low" | "medium" | "high"; hasGap: boolean }) {
    this.db
      .prepare("UPDATE ideas SET angle=?, why_me=?, test_format=?, confidence=?, has_gap=? WHERE id=?")
      .run(a.angle, a.whyMe, a.testFormat, a.confidence, a.hasGap ? 1 : 0, ideaId);
  }

  setStatus(ideaId: number, status: IdeaStatus) {
    this.db.prepare("UPDATE ideas SET status=? WHERE id=?").run(status, ideaId);
  }

  // ---- results
  addResult(r: { ideaId: number; testUrl?: string; platform?: string; publishedAt?: string; metricName: string; metricValue: number; notes?: string }) {
    this.db
      .prepare("INSERT INTO results (idea_id,test_url,platform,published_at,metric_name,metric_value,notes,logged_at) VALUES (?,?,?,?,?,?,?,?)")
      .run(r.ideaId, r.testUrl ?? null, r.platform ?? null, r.publishedAt ?? null, r.metricName, r.metricValue, r.notes ?? null, new Date().toISOString());
  }

  allResults(): ResultRow[] {
    return this.db.prepare("SELECT * FROM results ORDER BY id").all() as ResultRow[];
  }

  resultsSince(iso: string | null): ResultRow[] {
    return this.db.prepare("SELECT * FROM results WHERE logged_at > ? ORDER BY id").all(iso ?? "") as ResultRow[];
  }
}
