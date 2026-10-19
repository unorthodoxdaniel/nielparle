import "dotenv/config";
import { writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { loadConfig, resolvePath, type Config } from "./config";
import { performanceByIdea } from "./pipeline/score";
import { Store } from "./store";

/** Collects everything the page needs into plain JSON. */
export function dashboardData(store: Store, config: Config) {
  const perf = performanceByIdea(store.allResults());
  const results = store.allResults();
  const lastRun = store.db.prepare("SELECT * FROM runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").get() as
    | { id: number; finished_at: string; sources_ok: string; sources_failed: string; est_cost_usd: number; input_tokens: number; output_tokens: number }
    | undefined;
  return {
    niche: config.niche,
    minScore: config.min_demand_score,
    generatedAt: new Date().toISOString(),
    lastRun: lastRun && {
      id: lastRun.id, finishedAt: lastRun.finished_at, ok: JSON.parse(lastRun.sources_ok ?? "[]"), failed: JSON.parse(lastRun.sources_failed ?? "[]"),
      cost: lastRun.est_cost_usd, tokens: lastRun.input_tokens + lastRun.output_tokens,
    },
    ideas: store.allIdeas().map((i) => {
      let summary: unknown = null;
      try { summary = i.competitor_summary ? JSON.parse(i.competitor_summary) : null; } catch { /* keep null */ }
      return {
        id: i.id, title: i.title, description: i.description, status: i.status, score: i.demand_score, reasoning: i.score_reasoning,
        angle: i.angle, whyMe: i.why_me, testFormat: i.test_format, confidence: i.confidence, hasGap: i.has_gap,
        timesSeen: i.times_seen, firstSeen: i.first_seen, lastSeen: i.last_seen, summary,
        perf: perf.has(i.id) ? 2 ** perf.get(i.id)! : null,
        signals: store.signalsFor(i.id).slice(0, 8).map((s) => ({ source: s.source, title: s.title, url: s.url, engagement: s.engagement })),
        competitors: store.competitorsFor(i.id).map((c) => ({ title: c.title, url: c.url, format: c.format, depth: c.depth, freshness: c.freshness, covers: c.covers, misses: c.misses })),
        results: results.filter((r) => r.idea_id === i.id).map((r) => ({ metric: r.metric_name, value: r.metric_value, platform: r.platform, url: r.test_url, notes: r.notes, at: r.logged_at })),
      };
    }),
  };
}

export function renderDashboard(data: ReturnType<typeof dashboardData>): string {
  const json = JSON.stringify(data).replace(/</g, "\\u003c").replace(/[\u2028\u2029]/g, "");
  return PAGE.replace("/*DATA*/null", () => json);
}

export function writeDashboard(store: Store, config: Config): string {
  const path = resolvePath(config, config.storage.dashboard);
  writeFileSync(path, renderDashboard(dashboardData(store, config)));
  return path;
}

const PAGE = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Content Radar</title>
<style>
:root{--bg:#f7f6f3;--card:#fff;--ink:#1b1b1a;--mute:#6b6a66;--line:#e6e4de;--accent:#2b59c3;--good:#1f7a4d;--warn:#a4650b;--bad:#b3392f}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#201f1e;--ink:#ecebe7;--mute:#9a9892;--line:#33312e;--accent:#8aa9f5;--good:#5fc08c;--warn:#e0a24a;--bad:#ec7b70}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:22px;margin:0}.sub{color:var(--mute);margin:2px 0 18px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 14px}
.bar select,.bar input{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:7px 10px;font:inherit}
.bar input{flex:1;min-width:160px}
.warn{background:var(--card);border:1px solid var(--warn);border-radius:10px;padding:10px 14px;margin:0 0 14px;font-size:14px}
.warn b{color:var(--warn)}
.idea{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:0 0 10px}
.idea>summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:52px 1fr auto;gap:12px;padding:14px;align-items:start}
.idea>summary::-webkit-details-marker{display:none}
.score{font-size:20px;font-weight:650;text-align:center;border-radius:8px;padding:6px 0;background:var(--bg)}
.score small{display:block;font-size:11px;color:var(--mute);font-weight:400}
.t{font-weight:600}.d{color:var(--mute);font-size:14px}
.angle{margin-top:6px;font-size:14px}
.chips{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
.chip{font-size:12px;border:1px solid var(--line);border-radius:99px;padding:1px 9px;color:var(--mute);white-space:nowrap}
.chip.good{color:var(--good);border-color:var(--good)}.chip.warn{color:var(--warn);border-color:var(--warn)}.chip.bad{color:var(--bad);border-color:var(--bad)}
.body{padding:0 14px 14px;border-top:1px solid var(--line);display:grid;gap:14px}
.body h3{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:14px 0 4px}
.body ul{margin:0;padding-left:18px}.body li{margin:3px 0}
a{color:var(--accent)}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:5px 8px 5px 0;border-bottom:1px solid var(--line);vertical-align:top}
.empty{color:var(--mute);text-align:center;padding:40px 0}
@media (max-width:600px){.idea>summary{grid-template-columns:44px 1fr}.chips{grid-column:2;justify-content:flex-start}}
</style>
</head>
<body>
<main>
<h1>Content Radar</h1>
<p class="sub" id="sub"></p>
<div id="warn"></div>
<div class="bar">
  <input id="q" type="search" placeholder="Search ideas…">
  <select id="status"><option value="">All statuses</option><option>new</option><option>shortlisted</option><option>testing</option><option>won</option><option>parked</option></select>
  <select id="sort"><option value="score">Sort: score</option><option value="seen">Sort: times seen</option><option value="recent">Sort: most recent</option></select>
  <select id="gap"><option value="">Any gap</option><option value="1">Has a gap</option><option value="0">No clear gap</option></select>
</div>
<div id="list"></div>
</main>
<script>
const DATA = /*DATA*/null;
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = document.createElement(tag); Object.assign(n, props); kids.flat().forEach(k => n.append(k)); return n; };
const link = (href, text) => /^https?:/.test(href) ? el('a', { href, textContent: text, target: '_blank', rel: 'noopener' }) : document.createTextNode(text);
const chip = (text, cls = '') => el('span', { className: 'chip ' + cls, textContent: text });
const day = (iso) => iso ? iso.slice(0, 10) : '';
const section = (title, ...kids) => [el('h3', { textContent: title }), ...kids];

$('sub').textContent = DATA.niche + (DATA.lastRun ? ' · last run ' + day(DATA.lastRun.finishedAt) + ' (#' + DATA.lastRun.id + ', ' + DATA.lastRun.ok.length + ' sources OK' + (DATA.lastRun.cost ? ', ≈$' + DATA.lastRun.cost.toFixed(2) : '') + ')' : ' · no runs yet');
if (DATA.lastRun && DATA.lastRun.failed.length) {
  $('warn').append(el('div', { className: 'warn' }, el('b', { textContent: 'Last run had problems: ' }), DATA.lastRun.failed.map(f => f.source + ' — ' + f.error).join(' · ')));
}

function card(i) {
  const scoreCls = i.score == null ? '' : i.score >= DATA.minScore ? 'good' : '';
  const chips = el('div', { className: 'chips' }, chip(i.status, i.status === 'won' ? 'good' : i.status === 'parked' ? '' : 'warn'));
  if (i.hasGap === 0) chips.append(chip('no clear gap', 'bad'));
  if (i.confidence) chips.append(chip(i.confidence + ' confidence'));
  if (i.timesSeen > 1) chips.append(chip('seen ×' + i.timesSeen));
  if (i.perf != null) chips.append(chip(i.perf.toFixed(1) + '× typical', i.perf >= 1 ? 'good' : 'bad'));

  const head = el('summary', {},
    el('div', { className: 'score ' + scoreCls }, i.score == null ? '–' : i.score.toFixed(1), el('small', { textContent: '#' + i.id })),
    el('div', {}, el('div', { className: 't', textContent: i.title }), el('div', { className: 'd', textContent: i.description }),
      i.angle ? el('div', { className: 'angle', textContent: i.angle }) : ''),
    chips);

  const body = el('div', { className: 'body' });
  if (i.testFormat || i.whyMe) body.append(...section('Plan', el('div', {}, i.testFormat ? el('div', {}, el('b', { textContent: 'Test: ' }), i.testFormat) : '', i.whyMe ? el('div', {}, el('b', { textContent: 'Why you: ' }), i.whyMe) : '')));
  if (i.reasoning) body.append(...section('Demand', el('div', { textContent: i.reasoning })));
  if (i.signals.length) body.append(...section('Evidence (' + i.signals.length + ' shown)', el('ul', {}, i.signals.map(s => el('li', {}, link(s.url, s.title), el('span', { className: 'd', textContent: ' · ' + s.source + (s.engagement != null ? ' · ' + Math.round(s.engagement) : '') }))))));
  if (i.summary && i.summary.gaps) body.append(...section('Competitor gaps', el('div', { textContent: i.summary.common_approach }), el('ul', {}, i.summary.gaps.map(g => el('li', { textContent: g }))), i.summary.outdated.length ? el('div', { className: 'd', textContent: 'Outdated: ' + i.summary.outdated.join('; ') }) : ''));
  else if (i.summary && i.summary.note) body.append(...section('Competitors', el('div', { className: 'd', textContent: i.summary.note })));
  if (i.competitors.length) body.append(...section('Existing content', el('table', {}, el('tr', {}, ['Piece', 'Format', 'Depth', 'Misses'].map(h => el('th', { textContent: h }))),
    i.competitors.map(c => el('tr', {}, el('td', {}, link(c.url, c.title || c.url)), el('td', { textContent: [c.format, c.freshness].filter(Boolean).join(', ') }), el('td', { textContent: c.depth || '' }), el('td', { textContent: c.misses || '' }))))));
  if (i.results.length) body.append(...section('Your results', el('ul', {}, i.results.map(r => el('li', {}, r.value + ' ' + r.metric + (r.platform ? ' on ' + r.platform : '') + ' ', r.url ? link(r.url, 'link') : '', r.notes ? ' — ' + r.notes : '')))));
  body.append(el('div', { className: 'd', textContent: 'First seen ' + day(i.firstSeen) + ' · last seen ' + day(i.lastSeen) + ' · change status: npm run result -- --idea ' + i.id + ' --status shortlisted' }));
  return el('details', { className: 'idea' }, head, body);
}

function render() {
  const q = $('q').value.toLowerCase(), st = $('status').value, gap = $('gap').value, sort = $('sort').value;
  const rows = DATA.ideas.filter(i => (!st || i.status === st) && (!gap || String(i.hasGap) === gap) && (!q || (i.title + ' ' + i.description + ' ' + (i.angle || '')).toLowerCase().includes(q)));
  rows.sort((a, b) => sort === 'seen' ? b.timesSeen - a.timesSeen : sort === 'recent' ? b.lastSeen.localeCompare(a.lastSeen) : (b.score || 0) - (a.score || 0));
  $('list').replaceChildren(...(rows.length ? rows.map(card) : [el('div', { className: 'empty', textContent: DATA.ideas.length ? 'No ideas match.' : 'No ideas yet. Run npm run weekly.' })]));
}
['q', 'status', 'gap', 'sort'].forEach(id => $(id).addEventListener('input', render));
render();
</script>
</body>
</html>`;

function main() {
  const { values } = parseArgs({ options: { config: { type: "string" } } });
  const config = loadConfig(values.config);
  const store = Store.open(resolvePath(config, config.storage.db), true); // read-only copy
  try {
    console.log(`Wrote ${writeDashboard(store, config)}`);
  } finally {
    store.close();
  }
}

if (process.argv[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) main();
