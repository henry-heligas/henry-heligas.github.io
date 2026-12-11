// Builds ./connectivity/ (the 100-city atlas page) from the city_connectivity_atlas
// outputs. Every number on the page is read from those outputs; none is typed.
//
//   node build/build-connectivity.mjs [path/to/city_connectivity_atlas] [--no-images]
//
// Reads   outputs/report/profiles/{cities,periods}.json, outputs/stage1_scaling.csv,
//         outputs/stage2_models.csv, outputs/report/atlas/<slug>-{streets,transit}.png,
//         data/processed/{gtfs_feeds,gtfs_service_weeks}.csv, data/raw/gtfs/mobility_database_feeds.csv (feed credits)
// Writes  connectivity/index.html, connectivity/img/<slug>-{streets,transit}.webp,
//         connectivity/data/{cities,periods}.csv, connectivity/summary.js (for the link-preview card, build/og-cards.html)
//
//         build/agency-notices.json (notices the transit agencies' terms ask for)
// Needs `sharp` (tools/package.json) only for the images.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const here = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const SRC = path.resolve(args.find(a => !a.startsWith("--")) ?? path.join(here, "../../../city_connectivity_atlas"));
const OUT = path.join(here, "../connectivity");
const withImages = !args.includes("--no-images");

const die = m => { console.error("build-connectivity: " + m); process.exit(1); };
const readJson = p => JSON.parse(fs.readFileSync(path.join(SRC, p), "utf8"));
// CSV with quoted fields, doubled quotes and line breaks inside quotes
const parseCsv = text => {
  const rows = []; let row = [], cur = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) { if (ch === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += ch; }
    else if (ch === '"') q = true;
    else if (ch === ",") { row.push(cur); cur = ""; }
    else if (ch === "\n" || ch === "\r") { if (ch === "\r" && text[i + 1] === "\n") i++; row.push(cur); cur = ""; rows.push(row); row = []; }
    else cur += ch;
  }
  if (cur !== "" || row.length) { row.push(cur); rows.push(row); }
  return rows.filter(r => r.length > 1 || r[0] !== "");
};
const readCsv = p => {
  const [head, ...rows] = parseCsv(fs.readFileSync(path.join(SRC, p), "utf8"));
  return rows.map(r => {
    if (r.length !== head.length) die(`${p}: a row has ${r.length} fields, header has ${head.length}`);
    return Object.fromEntries(head.map((h, i) => [h, r[i]]));
  });
};
const one = (rows, pred, what) => {
  const hit = rows.filter(pred);
  if (hit.length !== 1) die(`expected exactly one row for ${what}, found ${hit.length}`);
  return hit[0];
};

const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// ---- data -------------------------------------------------------------
const citiesFile = readJson("outputs/report/profiles/cities.json");
const cities = citiesFile.rows;
const periods = readJson("outputs/report/profiles/periods.json").rows;
if (cities.length !== 100) die(`expected 100 urban areas, found ${cities.length}`);
const built = citiesFile.meta.find(m => m.label === "Built")?.value ?? die("no build date in cities.json");

const KEEP = ["slug", "name", "short_name", "population", "rank_population", "cbsa_title", "metro_region", "ua_role",
  "title_cities", "central_share", "rank", "connectivity_index", "pillar_streets", "pillar_transit", "rank_streets",
  "rank_transit", "intersection_density", "rank_intersection_density", "share_4way", "rank_share_4way",
  "share_dead_end", "rank_share_dead_end", "route_circuity", "rank_route_circuity", "service_intensity",
  "rank_service_intensity", "frequent_coverage", "rank_frequent_coverage", "transit_reach", "rank_transit_reach",
  "dvmt_per_capita", "rank_vmt", "co2_kg_per_person_day", "pred_vmt", "vmt_vs_predicted_pct",
  "transit_commute_share", "walk_bike_commute_share", "feeds_used", "feeds_failed", "n_central", "n_suburb",
  "streets_score_gap", "transit_score_gap"];
const NULLABLE = new Set(["n_central", "n_suburb", "streets_score_gap", "transit_score_gap"]);
const slim = cities.map(c => Object.fromEntries(KEEP.map(k => {
  if (!(k in c)) die(`cities.json has no field ${k}`);
  if (c[k] == null && !NULLABLE.has(k)) die(`${c.slug}: ${k} is missing`);
  return [k, c[k]];
})));
const bySlug = {};
for (const p of [...periods].sort((a, b) => a.order - b.order))
  (bySlug[p.slug] ??= []).push([p.label, p.hours_per_week, p.service_intensity, p.frequent_coverage, p.transit_reach]);
for (const c of slim) if (!bySlug[c.slug]) die(`${c.slug}: no period rows`);

// headline findings, from the model outputs
const s1 = readCsv("outputs/stage1_scaling.csv");
const s2 = readCsv("outputs/stage2_models.csv");
const SE = "cluster: metro region", FULL = "+ income, logistics";
const scale = m => one(s1, r => r.metric === m, `stage 1 ${m}`);
const model = (exposure, spec, variable) =>
  one(s2, r => r.exposure === exposure && r.spec === spec && r.se_type === SE && r.variable === variable,
    `stage 2 ${exposure}/${spec}/${variable}`);
const sgn = (v, d = 1) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d);
const q = t => `<span class="q">(${t})</span>`;
const num = (v, d) => Math.abs(+v).toFixed(d);
const ci = (lo, hi, d, unit = "") => q(`95% CI ${sgn(+lo, d)}${unit} to ${sgn(+hi, d)}${unit}`);
const sc = m => { const r = scale(m); return { v: +r.slope_per_10x_population, t: `${num(r.slope_per_10x_population, 2)} ${ci(r.slope_ci_low, r.slope_ci_high, 2)}` }; };
const md = (e, spec, v) => { const r = model(e, spec, v); return { v: +r.pct_vmt_per_unit, lo: +r.pct_ci_low, hi: +r.pct_ci_high, t: `${num(r.pct_vmt_per_unit, 1)}% ${ci(r.pct_ci_low, r.pct_ci_high, 1, "%")}` }; };
const f = { idx: sc("connectivity_index"), tr: sc("pillar_transit"), st: sc("pillar_streets"),
  raw: md("index", "no controls", "connectivity_index"), full: md("index", FULL, "connectivity_index"),
  pt: md("pillars", FULL, "pillar_transit"), ps: md("pillars", FULL, "pillar_streets") };
// the sentences below state directions in words, so the build stops if the numbers stop agreeing with them
if (!(f.idx.v > 0 && f.tr.v > f.st.v && f.st.v > 0)) die("finding 1 wording no longer matches stage1_scaling.csv");
if (!(f.raw.v < 0 && f.full.v < 0 && f.full.hi < 0 && Math.abs(f.full.v) < Math.abs(f.raw.v))) die("finding 2 wording no longer matches stage2_models.csv");
if (!(f.pt.v < 0 && f.pt.hi < 0 && f.ps.v < 0 && f.ps.lo < 0 && f.ps.hi > 0)) die("finding 3 wording no longer matches stage2_models.csv");
const findings = [
  ["Bigger cities are better connected, mostly through transit.",
    `Take two urban areas, one with ten times the population of the other. The larger one scores ${f.idx.t} standard deviations higher on the index. Most of that is transit, which is ${f.tr.t} higher. Streets are ${f.st.t} higher.`],
  ["Better-connected cities drive less.",
    `An urban area one standard deviation higher on the index drives ${f.raw.t} fewer vehicle-miles per person. Part of that is because connected places also tend to be bigger and denser. Between places alike in size, density, income and freight, the difference is ${f.full.t}.`],
  ["Transit carries the result. Street layout alone does not.",
    `The index is half streets and half transit, so the same comparison can be run on each half separately. Between places alike in size, density, income and freight, one standard deviation more transit goes with ${f.pt.t} less driving. One standard deviation more street connectivity goes with ${f.ps.t} less, and that range crosses zero: on these data, a well-connected street grid without the transit shows no clear link to less driving.`],
];

// ---- map tiles ---------------------------------------------------------
// Drawn by the atlas repo's src/tiles.py into work/tiles (one picture per sampled square and per transit
// origin, no text in the picture). Captions are page text, taken here from
// tiles.json and checked against the study's own squares.json row by row.
const TILES = path.resolve(args.find(a => a.startsWith("--tiles="))?.slice(8) ?? path.join(here, "../work/tiles"));
if (!fs.existsSync(path.join(TILES, "tiles.json"))) die(`no tiles.json in ${TILES}; run <atlas>/.venv/bin/python <atlas>/src/tiles.py --out work/tiles`);
const tilesFile = JSON.parse(fs.readFileSync(path.join(TILES, "tiles.json"), "utf8"));
const sqSrc = new Map(JSON.parse(fs.readFileSync(path.join(SRC, "outputs/report/profiles/squares.json"), "utf8")).rows.map(r => [`${r.slug}|${r.point}`, r]));
// The Census Bureau's official names for consolidated city-counties, shortened for a caption.
// tiles.json keeps the official name; a new "(balance)" name stops the build until it is listed here.
const PLACE_SHORT = {
  "Nashville-Davidson metropolitan government (balance)": "Nashville",
  "Louisville/Jefferson County metro government (balance)": "Louisville",
  "Augusta-Richmond County consolidated government (balance)": "Augusta",
  "Indianapolis city (balance)": "Indianapolis",
  "Milford city (balance)": "Milford",
};
const shortPlace = (p, slug) => {
  const m = p.match(/^(.*?)(, [A-Z]{2})?$/), name = PLACE_SHORT[m[1]] ?? m[1];
  if (/\(balance\)|government/.test(name)) die(`${slug}: place name "${p}" needs a short form in PLACE_SHORT`);
  return name + (m[2] ?? "");
};
const maps = {}; let nPictures = 0; const toCopy = [];
for (const c of slim) {
  const t = tilesFile.cities[c.slug] ?? die(`no tiles for ${c.slug}`);
  if (t.squares.length !== 20) die(`${c.slug}: ${t.squares.length} squares, expected 20`);
  if (!t.transit || t.transit.length > 2) die(`${c.slug}: transit maps missing or too many`);
  t.squares.forEach((q, k) => {
    const r = sqSrc.get(`${c.slug}|${q.point}`) ?? die(`${c.slug}: square ${q.point} is not in squares.json`);
    for (const f of ["streets_score", "intersection_density", "share_4way", "share_dead_end", "route_circuity"])
      if ((q[f] == null) !== (r[f] == null) || (q[f] != null && Math.abs(q[f] - r[f]) > 1e-6)) die(`${c.slug} square ${q.point}: caption ${f} ${q[f]} differs from the study's ${r[f]}`);
    const prev = k ? t.squares[k - 1].streets_score : null;      // unscored squares come last
    if (k && (prev == null ? q.streets_score != null : q.streets_score != null && q.streets_score > prev + 1e-9)) die(`${c.slug}: squares not in score order`);
    if (!q.place) die(`${c.slug} square ${q.point}: no place name`);
    if (q.file) { if (q.file !== `${c.slug}-sq${String(k).padStart(2, "0")}.webp`) die(`${c.slug}: unexpected tile name ${q.file}`); toCopy.push(q.file); }
  });
  t.transit.forEach((x, j) => { if (x.file !== `${c.slug}-transit${j}.webp`) die(`${c.slug}: unexpected transit name ${x.file}`); toCopy.push(x.file); });
  maps[c.slug] = {
    sq: t.squares.map(q => [q.file ? 1 : 0, shortPlace(q.place, c.slug), q.neighbourhood ?? "", q.location === "central" ? 1 : 0, q.streets_score == null ? null : +q.streets_score.toFixed(2), Math.round(q.intersection_density), +q.share_4way.toFixed(3), +q.share_dead_end.toFixed(3), q.route_circuity == null ? null : +q.route_circuity.toFixed(2)]),
    tr: t.transit.map(x => [x.label, +x.score.toFixed(2), +x.reach.toFixed(3), x.long_links_dashed]),
  };
}
for (const f of toCopy) if (!fs.existsSync(path.join(TILES, f))) die(`missing picture ${f} in ${TILES}`);
nPictures = toCopy.length;
if (withImages) {
  const dir = path.join(OUT, "img");
  fs.mkdirSync(dir, { recursive: true });
  for (const f of fs.readdirSync(dir)) fs.rmSync(path.join(dir, f));      // generated folder: nothing else lives here
  for (const f of toCopy) fs.copyFileSync(path.join(TILES, f), path.join(dir, f));
}

// transit feed credits: which agencies' schedules each urban area's numbers rest on
const cat = Object.fromEntries(readCsv("data/raw/gtfs/mobility_database_feeds.csv").map(r => [r.id, r]));
const weeks = Object.fromEntries(readCsv("data/processed/gtfs_service_weeks.csv").map(r => [r.uace + "|" + r.feed, r]));
const feeds = readCsv("data/processed/gtfs_feeds.csv").map(r => {
  const c = cat[r.id] ?? die(`feed ${r.id} is not in the Mobility Database catalogue file`);
  const w = weeks[r.uace + "|" + r.id] ?? die(`feed ${r.id} (${r.city}) has no row in gtfs_service_weeks.csv`);
  return { urban_area: r.city, provider: r.provider, feed_name: r.name, mobility_database_id: r.id,
    used: w.error ? "no" : "yes", reason_not_used: w.error, licence_or_terms_url: c["urls.license"] };
});
// the list must agree with the counts each profile prints
for (const c of cities) {
  const mine = feeds.filter(r => r.urban_area === c.name), used = mine.filter(r => r.used === "yes").length;
  if (used !== c.feeds_used || mine.length - used !== c.feeds_failed)
    die(`${c.slug}: feed list has ${used} used and ${mine.length - used} not, profile says ${c.feeds_used} and ${c.feeds_failed}`);
}
const usedFeeds = feeds.filter(r => r.used === "yes");
// notices the agencies' terms ask for, shown with each urban area that uses their schedule
const NOTICES = JSON.parse(fs.readFileSync(path.join(here, "agency-notices.json"), "utf8")).notices;
const nameToSlug = Object.fromEntries(cities.map(c => [c.name, c.slug]));
const noticesBySlug = {}, noticesUsed = new Set();
for (const r of usedFeeds) NOTICES.forEach((n, i) => {
  if (![].concat(n.match).some(m => r.licence_or_terms_url.includes(m))) return;
  const list = (noticesBySlug[nameToSlug[r.urban_area] ?? die(`no profile for ${r.urban_area}`)] ??= []);
  if (!list.includes(i)) list.push(i);
  noticesUsed.add(i);
});
NOTICES.forEach((n, i) => { if (!noticesUsed.has(i)) console.warn(`build-connectivity: notice for ${n.agency} matches no used feed; left off the page`); });
const noticeHtml = n => `<strong>${esc(n.agency)}:</strong> ${esc(n.text)}` + (n.link ? ` <a href="${esc(n.link)}">${esc(n.link.replace(/^https?:\/\/(www\.)?/, ""))}</a>` : "");
const nFeeds = new Set(usedFeeds.map(r => r.mobility_database_id)).size, nProviders = new Set(usedFeeds.map(r => r.provider)).size;

// ---- page -------------------------------------------------------------
const zeroReach = [...sqSrc.values()].filter(r => r.transit_reach === 0).length;
const data = JSON.stringify({ cities: slim, periods: bySlug, maps, zeroReach, nSquares: sqSrc.size, longLinkKm: tilesFile.long_link_m / 1000, notices: NOTICES.map(noticeHtml), cityNotices: noticesBySlug }).replace(/</g, "\\u003c");
const html = fs.readFileSync(path.join(here, "connectivity.template.html"), "utf8")
  .replace("/*DATA*/null", () => data)
  .replace("<!--FINDINGS-->", () => findings.map(([h, p]) => `<li><strong>${esc(h)}</strong> ${p}</li>`).join("\n      "))
  .replaceAll("<!--BUILT-->", () => esc(built))
  .replace("<!--NOTICES-->", () => [...noticesUsed].sort((a, b) => a - b).map(i => `<li>${noticeHtml(NOTICES[i])}</li>`).join("\n      "))
  .replace("<!--NFEEDS-->", () => nFeeds.toLocaleString("en-US")).replace("<!--NPROVIDERS-->", () => nProviders.toLocaleString("en-US"));
for (const marker of ["/*DATA*/", "<!--FINDINGS-->", "<!--BUILT-->", "<!--NFEEDS-->", "<!--NPROVIDERS-->", "<!--NOTICES-->"]) if (html.includes(marker)) die(`template marker ${marker} left unfilled`);
fs.mkdirSync(path.join(OUT, "data"), { recursive: true });
fs.writeFileSync(path.join(OUT, "index.html"), html);

// downloads: every field of the profiles, as CSV
const csvCell = v => v == null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
const toCsv = rows => [Object.keys(rows[0]), ...rows.map(r => Object.keys(rows[0]).map(k => r[k]))].map(r => r.map(csvCell).join(",")).join("\n") + "\n";
fs.writeFileSync(path.join(OUT, "data", "cities.csv"), toCsv(cities));
fs.writeFileSync(path.join(OUT, "data", "periods.csv"), toCsv(periods));
fs.writeFileSync(path.join(OUT, "data", "transit_feeds.csv"), toCsv(feeds));


// the link-preview card (build/og-cards.html) reads this
const summary = { built, cities: slim.map(c => [c.slug, c.short_name, +c.connectivity_index.toFixed(3), +c.dvmt_per_capita.toFixed(2), c.ua_role === "suburban" ? 1 : 0]) };
fs.writeFileSync(path.join(OUT, "summary.js"), `/* Generated by build/build-connectivity.mjs for the link-preview card, build/og-cards.html. */\nwindow.CONNECTIVITY = ${JSON.stringify(summary)};\n`);
console.log(`connectivity/index.html: ${slim.length} urban areas, ${nPictures} pictures, data built ${built}`);
