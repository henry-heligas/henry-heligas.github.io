#!/usr/bin/env python3
"""Write the Tools case pages (tools/<tool>/index.html) from their templates and the tools' own records.

Every number on a case page is read from the records a tool wrote, never typed into the template.
A template carries tokens that this script fills:

  {{money:T1.central}}             a value, as "$64 million" (two significant figures)
  {{money:T1.p5}} {{money:T1.p95}}  the 5th and 95th percentiles of a sweep's joint draws
  {{money:T1.threshold}}            a sweep's stated threshold
  {{money:R1.S-3.net.carbon}}       a run's result for one scenario and measure
  {{int:R1.input.population}}       a run's input, rounded to the nearest thousand
  {{int:T1.mc.n}}                   a sweep's number of joint draws
  {{num:T1.switch.causal_share}}    the value at which an input pushes the figure across the threshold
  {{pct:T1.mc.prob_below_threshold}} the share of joint draws below the threshold
  {{count:ledger}}                  the number of inputs in the study's ledger
  {{fig:<name>}}                    a chart (drawn here in HTML, so its text stays readable at any width)
  {{provenance}}                    where the figures came from: records, engine version, date, revision

The hydrology case reads two runs, cop (Copernicus terrain) and fab (FABDEM). A key names one run
(fab.set.storm_mm), every run (*.site, one value each) or neither (set.storm_mm: both runs must agree).
Keys joined by commas give a range, "81–93%"; a/b is a ratio and a - b a difference (taken first).
  {{val:set.storm_mm}}  a setting or year as recorded    {{ha:cop.present.coastal_flooded_ha}}  hectares
  {{km2:...}} square kilometres   {{mm:...}} millimetres   {{deg:...}} °C   {{chg:...}} +14%   {{pc:...}} 14%
  {{people:*.pop.present.hrsl}} two significant figures, "6.1 million"   {{mn:...}} millions, 6.1   {{n:...}} a count
  {{pct:...}} a share   {{less:a/b}} {{more:a/b}} how much smaller or larger a is than b   {{times:a/b}}
  {{csi:*.jrc.critical_success_index}}    {{least:...}} the smallest share    {{about:...}} to the nearest 10%
  Heads: set, site, cell, <case>.<field>, jrc, river, pop.<case>.<map>, emergent.<map>, emergent_ha, dense,
  dense_km2, tier.<rain tier>, st.<rain uplift %>.<field>, ens.members, ens.<ssp>.<field>[.<p10|median|p90>],
  haz.<case>.<class> (people in the sea's flooding in that hazard class or worse), hazdepth.<class> (its deepest, m)
  {{means:H3}}          a hazard class's meaning, in the record's words
  {{fig:cases}}         the four climate cases (Table 1)     {{fig:people}}  people in the flood by case (Fig. 2)
  {{fig:depth}}         people by depth of the sea's flooding, today and in 2100 (Fig. 3)
  {{spots:noskill}}     the widest distance (m) within which the model finds the flooding spots no more often than chance
  {{sweep:plateau}}     the lowest swept stage (m) from which every higher stage fits JRC's map within 0.01 of the best
  {{img:<file>}}        a map in the page's folder; the page is not written while one is missing
  {{src:S2143}}         the address of a source in the reference library's committed register (a background fact's link)

It stops if a token is left unfilled, if the records are not committed, or if a record fails its checks.

  python3 build/build-cases.py [--impact-study ~/code/impact-sample-buffalo-gap] [--hydroplan-rev REV]

Run from the site root, before build/launch.py (which writes the sitemap).
"""
import argparse, glob, hashlib, html, itertools, json, math, os, re, subprocess, sys
from datetime import datetime

ap = argparse.ArgumentParser()
ap.add_argument("--impact-study", default=os.path.expanduser("~/code/impact-sample-buffalo-gap"))
ap.add_argument("--hydroplan", default=os.path.expanduser("~/code/climate_hydrology_toolset"))
ap.add_argument("--hydroplan-rev", default="2d38278", help="the hydroplan commit that holds docs/mumbai/records")
ap.add_argument("--library", default=os.path.expanduser("~/code/reference-library"))
args = ap.parse_args()


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout


def source(sid, register={}):
    """The address of a source the reference library fetched and registered, read from its last commit."""
    if not register:
        register.update((r["id"], r) for r in map(json.loads, git(args.library, "show", "HEAD:sources/register.jsonl").splitlines()))
    r = register.get(sid)
    if not r or r["outcome"] != "ok": sys.exit(f"build-cases: {sid} is not a readable source in the library's committed register")
    return html.escape(r["final_url"] or r["url"])


def sig2(v):
    """Round to two significant figures."""
    if v == 0: return 0.0
    d = 2 - int(math.floor(math.log10(abs(v)))) - 1
    return round(v, d)


def money(v):
    v = sig2(v)
    if abs(v) >= 1e9: s, unit = v / 1e9, "billion"
    elif abs(v) >= 1e6: s, unit = v / 1e6, "million"
    else: return f"${v:,.0f}"
    s = f"{s:.1f}".rstrip("0").rstrip(".") if s < 10 else f"{s:,.0f}"
    return f"${s} {unit}"


def millions(v):
    return f"{v / 1e6:,.0f}"


# ---------------------------------------------------------------- economic impact: the Buffalo sample study
def economic_impact():
    study = args.impact_study
    if git(study, "status", "--porcelain", "study/records"):
        sys.exit("build-cases: the study's records have uncommitted changes; commit them first")
    rev = git(study, "rev-parse", "--short", "HEAD").strip()
    # the engine that made the records, as the log stamps each run and sweep (not the pin, which can move later)
    made_by = {(json.loads(l).get("core") or {}).get("by") for l in git(study, "show", "HEAD:study/log.jsonl").splitlines()
               if l.strip() and json.loads(l)["type"] in ("RunMove", "SensitivityMove")}
    if len(made_by) != 1 or None in made_by: sys.exit(f"build-cases: runs and sweeps were not made by one engine: {made_by}")
    version = made_by.pop().removeprefix("eia ")
    ledger = len(re.findall(r"^  - id: A\d+$", git(study, "show", "HEAD:study/study.yaml"), flags=re.M))
    rec = {}
    for f in glob.glob(os.path.join(study, "study", "records", "*.json")):
        r = json.load(open(f, encoding="utf8")); rec[r["id"]] = r
    for r in rec.values():  # a run's checks must all pass before its numbers are shown
        for c in r.get("checks", []):
            if c.get("verdict", "pass") != "pass": sys.exit(f"build-cases: {r['id']} has a failing check")
        for x in r.get("results", []):
            if x.get("verdict", "pass") != "pass": sys.exit(f"build-cases: {r['id']} {x['metric']} did not pass")

    def value(key):
        rid, rest = key.split(".", 1); r = rec[rid]
        if rest == "central": return r["central"]
        if rest == "threshold": return r["threshold"]
        if rest in ("p5", "p95"): return r["monte_carlo"][rest]
        if rest.startswith("mc."): return r["monte_carlo"][rest[3:]]
        if rest.startswith("input."):
            return next(i["value"] for i in r["inputs"] if i["parameter"] == rest[6:])
        if rest.startswith("switch."):
            return next(s["switching_value"] for s in r["swings"] if s["parameter"] == rest[7:])
        scen, metric = rest.split(".", 1)  # R1.S-3.net.carbon
        return next(x["value"] for x in r["results"] if x["scenario"] == scen and x["metric"] == metric)

    def range_chart():
        # yearly cost of driving by case and approach: central value, and the 5th to 95th percentile
        rows = [("Close a quarter of the gap", [("T1", "Main approach", ""), ("T5", "Household studies", "alt")]),
                ("Close the whole gap", [("T10", "Main approach", "")]),
                ("The whole gap, at face value", [("T2", "Main approach", ""), ("T6", "Household studies", "alt")])]
        top = max(rec[r]["monte_carlo"]["p95"] for _, g in rows for r, _, _ in g)
        step = 100e6; hi = math.ceil(top * 1.12 / step) * step; ticks = int(hi / step)
        x = lambda v: f"{100 * v / hi:.2f}%"
        # the central value sits in its own column, never at a bar's end, where it would read as the bar's end
        out = [f'<ol class="rc num" style="--ticks: {ticks}">']
        for group, items in rows:
            out.append(f'  <li class="rc-group">{group}</li>')
            for rid, label, cls in items:
                r = rec[rid]; lo, c, up = r["monte_carlo"]["p5"], r["central"], r["monte_carlo"]["p95"]
                tip = f"{label}: {money(c)} a year, {money(lo)} to {money(up)} (record {rid})"
                out.append(f'  <li class="rc-row {cls}" title="{html.escape(tip)}"><span class="rc-lab">{label}<span class="rc-v2" aria-hidden="true">, {money(c)}</span><span class="vh">: {money(c)} a year, {money(lo)} to {money(up)}</span></span>'
                           f'<span class="rc-track" aria-hidden="true"><span class="rc-bar" style="left:{x(lo)};width:{100 * (up - lo) / hi:.2f}%"></span>'
                           f'<span class="rc-dot" style="left:{x(c)}"></span></span>'
                           f'<span class="rc-num" aria-hidden="true">{money(c)}</span></li>')
        out.append("</ol>")
        out.append('<div class="rc-axis num" aria-hidden="true">' + "".join(f'<span style="left:{100 * i / ticks:.2f}%">{millions(i * step)}</span>' for i in range(ticks + 1)) + "</div>")
        out.append('<p class="rc-axis-t">Millions of dollars a year; central value on the right</p>')
        return "\n".join(out)

    def tornado():
        # the quarter-of-the-gap figure (T1), each input moved alone across its range
        labels = {"causal_share": ("Share of the association that is cause", "A12"),
                  "beta_index": ("How much less driving per unit of connectivity", "A9"),
                  "streets_gap": ("Size of the street gap in Buffalo", "A4"),
                  "voc": ("Running cost per mile", "A25"),
                  "cong_cost": ("Congestion cost per mile", "A26")}
        r = rec["T1"]; sw = sorted(r["swings"], key=lambda s: -s["swing"])[:5]
        assert [s["parameter"] for s in sw] == list(labels), [s["parameter"] for s in sw]
        top = max(s["output_high"] for s in sw); step = 20e6; hi = math.ceil(top * 1.22 / step) * step; ticks = int(hi / step)
        x = lambda v: f"{100 * v / hi:.2f}%"
        cents = lambda v: "$" + (f"{v:.3f}"[:-1] if f"{v:.3f}".endswith("0") else f"{v:.3f}")  # $0.30, $0.039
        fmts = {"causal_share": lambda v: f"{v:.1f}", "beta_index": lambda v: f"{v:.3f}", "streets_gap": lambda v: f"{v:.2f}",
                "voc": cents, "cong_cost": cents}
        fmt = lambda p, v: fmts[p](v)
        out = [f'<ol class="rc tor" style="--ticks: {ticks}">']
        for s in sw:
            p = s["parameter"]; name, aid = labels[p]
            lo, up = min(s["output_low"], s["output_high"]), max(s["output_low"], s["output_high"])
            tip = f"{name} ({aid}), {fmt(p, s['low'])} to {fmt(p, s['high'])}: {money(lo)} to {money(up)}"
            out.append(f'  <li class="rc-row" title="{html.escape(tip)}"><span class="rc-lab">{name} <small>{fmt(p, s["low"])} to {fmt(p, s["high"])}</small><span class="vh">: {money(lo)} to {money(up)} a year</span></span>'
                       f'<span class="rc-track" aria-hidden="true"><span class="rc-line" style="left:{x(r["central"])}"></span><span class="rc-line dash" style="left:{x(r["threshold"])}"></span>'
                       f'<span class="rc-bar thick" style="left:{x(lo)};width:{100 * (up - lo) / hi:.2f}%"></span>'
                       f'<span class="rc-val before" style="left:{x(lo)}">{millions(lo)}</span><span class="rc-val after" style="left:{x(up)}">{millions(up)}</span></span></li>')
        out.append("</ol>")
        out.append('<div class="rc-axis" aria-hidden="true">' + "".join(f'<span style="left:{100 * i / ticks:.2f}%">{millions(i * step)}</span>' for i in range(ticks + 1)) + "</div>")
        out.append('<p class="rc-axis-t">Millions of dollars a year, closing a quarter of the gap</p>')
        return "\n".join(out)

    days = sorted({rec[k]["timestamp"][:10] for k in rec})
    made = ", ".join(datetime.strptime(d, "%Y-%m-%d").strftime("%-d %B %Y") for d in days)
    runs = sorted(k for k in rec if k.startswith("R")); sweeps = sorted((k for k in rec if k.startswith("T")), key=lambda k: int(k[1:]))
    provenance = (f"Every figure on this page is read from the study’s own records: runs {runs[0]} to {runs[-1]} and sweeps "
                  f"{sweeps[0]} to {sweeps[-1]}, made with the eia engine {version} on {made} (UTC), at revision {rev} of the study. "
                  f"Values are rounded to two significant figures.")

    def fill(tok):
        kind, _, key = tok.partition(":")
        if tok == "provenance": return provenance
        if kind == "fig": return {"range": range_chart, "tornado": tornado}[key]()
        if kind == "count" and key == "ledger": return str(ledger)
        v = value(key)
        if kind == "money": return money(v)
        if kind == "int": return f"{v:,.0f}" if v < 100000 else f"{round(v, -3):,.0f}"
        if kind == "num": return f"{v:.2f}"
        if kind == "pct": return f"{100 * v:.0f}%"
        raise KeyError(tok)

    return "economic-impact", fill


# ---------------------------------------------------------------- hydrology: hydroplan's Mumbai screening, on two terrains
def hydrology():
    repo, base = args.hydroplan, "docs/mumbai/records"
    rev = git(repo, "rev-parse", "--short", args.hydroplan_rev + "^{commit}").strip()
    show = lambda p: subprocess.run(["git", "-C", repo, "show", f"{rev}:{base}/{p}"], check=True, capture_output=True).stdout
    man = json.loads(show("manifest.json"))
    runs = {"cop": "mumbai_copernicus_080", "fab": "mumbai_fabdem_080"}
    meta = {r["id"]: r for r in man["runs"]}
    rec = {}
    for k, run in runs.items():  # each file must be the one the manifest hashed, in an output format this reads
        rec[k] = {}
        for name, digest in meta[run]["files"].items():
            b = show(f"{run}/{name}")
            if hashlib.sha256(b).hexdigest() != digest: sys.exit(f"build-cases: {run}/{name} does not match its SHA-256 in the manifest")
            rec[k][name] = json.loads(b)
        if rec[k]["summary.json"]["format_version"].split(".")[0] != "1": sys.exit(f"build-cases: {run} has an output format this does not read")
    sweep = man["sweeps"][0]  # the stage sweep behind the calibration
    b = show(f"{sweep['id']}/calibration.json")
    if hashlib.sha256(b).hexdigest() != sweep["files"]["calibration.json"]: sys.exit(f"build-cases: {sweep['id']} does not match its SHA-256")
    cal = json.loads(b)
    made_by = {meta[r]["hydroplan_version"] for r in runs.values()}
    if len(made_by) != 1: sys.exit(f"build-cases: the runs were not made by one hydroplan: {made_by}")
    cases = [c["case"] for c in rec["fab"]["summary.json"]["summary"]["cases"]]
    hz = {}  # the sea's flooding by hazard class (depth only), sorted afterwards from each run's rasters
    for k, run in runs.items():
        name = f"hazard_classes/{run}.json"; b = show(name)
        if hashlib.sha256(b).hexdigest() != man["hazard_classes"]["files"][name]: sys.exit(f"build-cases: {name} does not match its SHA-256")
        h = json.loads(b); hz[k] = h
        if not h["run"].endswith("/" + run): sys.exit(f"build-cases: {name} was made from {h['run']}")
        for c in rec[k]["summary.json"]["summary"]["cases"]:  # the classes must add up to the run's land flooded from the sea
            land = sum(x["land_ha"] for x in h["hazard_classes"]["results"][f"{c['case']}/existing"])
            if abs(land - c["coastal_flooded_ha"]) > 0.05: sys.exit(f"build-cases: {name}'s classes do not add up to {c['case']}'s coastal flooding")
    hz_by = {(h["hydroplan_version"], h["made_utc"][:10]) for h in hz.values()}
    if len(hz_by) != 1: sys.exit(f"build-cases: the hazard classes were not sorted by one hydroplan: {hz_by}")

    def value(key):
        if "/" in key:
            a, b = key.split("/"); return value(a) / value(b)
        if " - " in key:
            a, b = key.split(" - "); return value(a) - value(b)
        run, _, rest = key.partition(".")
        if run not in rec:  # a value both runs share: they must agree
            vs = {value(f"{r}.{key}") for r in rec}
            if len(vs) != 1: sys.exit(f"build-cases: the two runs differ on {key}: {vs}")
            return vs.pop()
        s, (head, _, tail) = rec[run]["summary.json"], rest.partition(".")
        if head == "set": return next(x["value"] for x in s["context"]["settings"] if x["key"] == tail)
        if head == "site": return s["summary"]["site_area_ha"]
        if head == "cell": return s["summary"]["cellsize_m"]
        if head in cases: return next(c[tail] for c in s["summary"]["cases"] if c["case"] == head)
        if head == "jrc": return rec[run]["compare/jrc-rp100/metrics.json"]["cases"]["present/existing"][tail]
        if head == "river": return rec[run]["compare/osm-waterways/metrics.json"]["by_name"][tail]["captured_pct"] / 100
        pop, ens = s["summary"]["population"], s["summary"]["ensemble"]
        if head == "haz":  # people where the sea's flood reaches this class or worse (the median of the two maps)
            case, cls = tail.split("."); return sum(x["people"] for x in hz[run]["hazard_classes"]["results"][f"{case}/existing"] if x["class"] >= cls)
        if head == "hazdepth": return next(x["max_depth_m"] for x in hz[run]["hazard_classes"]["classes"] if x["class"] == tail)
        if head == "pop":  # residents in a case's flood extent, on one population map
            case, m = tail.split("."); return pop["flooded"][f"{case}/existing"][m]
        if head == "emergent": return pop["climate_emergent"][tail]  # residents flooded in 2100-upper but not today
        if head == "emergent_ha": return s["summary"]["climate_emergent_flood_ha"]
        if head == "dense": return pop["dense_share_of_flooded_pct"] / 100
        if head == "dense_km2": return pop["dense_people_km2"]
        if head == "tier": return s["summary"]["assumptions"]["rain_tiers"][tail]["rate_at_duration_pct_per_c"]
        if head == "st":  # the stress test: rain raised alone, the sea as it is now
            pct, f = tail.split("."); return next(x[f] for x in s["summary"]["stress_test"] if x["rain_uplift_pct"] == int(pct))
        if head == "ens":
            if tail in ("members", "simulations"): return ens[tail]
            ssp, _, f = tail.partition("."); x = next(x for x in ens["spread"] if x["scenario"] == ssp)
            return x[f] if f == "models" else x[f.split(".")[0]][f.split(".")[1]]
        raise KeyError(key)

    def noskill():
        # the widest buffer within which the listed flooding spots fall in the flood no more often than chance, on both runs
        spots = [r["compare/flood-spots/metrics.json"]["buffers"] for r in rec.values()]
        ok = list(itertools.takewhile(lambda b: all(s[b]["skill"] <= 0 for s in spots), sorted(spots[0], key=lambda b: float(b[:-1]))))
        if not ok: sys.exit("build-cases: the model shows skill on the flooding spots; the page says it does not")
        return ok[-1][:-1]

    def plateau():
        # the lowest stage from which every higher one scores within 0.01 of the sweep's best against JRC
        csi = [(s["value"], s["jrc100"]["critical_success_index"]) for s in sorted(cal["sweep"], key=lambda s: s["value"])]
        best = max(c for _, c in csi)
        return f"{next(v for i, (v, _) in enumerate(csi) if all(round(best - c, 3) <= 0.01 for _, c in csi[i:])):g}"

    def image(name):
        p = os.path.join("tools", "hydrology", name)
        if not os.path.exists(p):  # left as a token, so the page is not written
            print(f"build-cases: missing map {p}", file=sys.stderr); return "{{img:" + name + "}}"
        b = open(p, "rb").read(24)
        size = f' width="{int.from_bytes(b[16:20], "big")}" height="{int.from_bytes(b[20:24], "big")}"' if b[:8] == b"\x89PNG\r\n\x1a\n" else ""
        return f'src="{html.escape(name)}"{size}'

    pct = lambda v: f"{100 * v:.0f}%"
    people = lambda v: f"{sig2(v) / 1e6:.1f} million" if sig2(v) >= 1e6 else f"{sig2(v):,.0f}"
    fmt = {"val": lambda v: f"{v:g}", "ha": lambda v: f"{v:,.0f}", "pct": pct, "least": pct, "csi": lambda v: f"{v:.2f}",
           "less": lambda v: pct(1 - v), "more": lambda v: pct(v - 1), "times": lambda v: f"{v:.1f}",
           "about": lambda v: f"{10 * round(10 * v)}%", "km2": lambda v: f"{v / 100:,.0f}", "mm": lambda v: f"{v:,.0f}",
           "deg": lambda v: f"{v:.1f}", "chg": lambda v: f"+{v:.0f}%", "pc": lambda v: f"{v:.0f}%", "people": people,
           "mn": lambda v: f"{v / 1e6:.1f}", "n": lambda v: f"{v:,.0f}"}
    day = {datetime.fromisoformat(meta[r]["run_utc"]).strftime("%-d %B %Y") for r in runs.values()}
    provenance = (f"Every figure on this page is read from the study’s own records. They are its two runs, one on each terrain, made with "
                  f"hydroplan {made_by.pop()} on {' and '.join(sorted(day))} (UTC). The records are at revision {rev} of hydroplan’s "
                  f"repository, with the stage sweep behind the calibration, run on "
                  f"{datetime.fromisoformat(sweep['written_utc']).strftime('%-d %B %Y')}. Areas are rounded to the square kilometre and shares to the percent. Counts of people are rounded to two "
                  f"significant figures, or to the nearest 10,000 in Fig. 2. The sea’s flooding was sorted by depth from those runs’ maps with "
                  f"hydroplan {next(iter(hz_by))[0]} on {datetime.fromisoformat(next(iter(hz_by))[1]).strftime('%-d %B %Y')}.")

    heads = [("present", "Today"), ("2050-central", "2050, central"), ("2100-upper", "2100, upper"), ("high-end", "High end")]
    if [c for c, _ in heads] != cases: sys.exit(f"build-cases: the runs' cases are not the four this page describes: {cases}")

    def cases_table():
        # Table 1: what each case assumes and what it floods; ranges span the two terrains (and, for people, the two maps)
        rows = [("Global warming, °C", "deg:{c}.gwl_c"), ("Rain in the storm, mm", "mm:{c}.precip_mm"),
                ("Change in rain", "chg:{c}.precip_change_pct"), ("Sea-level rise, m", "val:{c}.sea_level_rise_m"),
                ("Land flooded, km²", "km2:*.{c}.flooded_land_ha"), ("from the sea", "km2:*.{c}.coastal_flooded_ha"),
                ("from rivers and creeks", "km2:*.{c}.riverine_flooded_ha"),
                ("People on that land, millions", "mn:*.pop.{c}.ghs_pop_2020, *.pop.{c}.hrsl")]
        out = ['<div class="scroll"><table class="cases">',
               '<thead><tr><td></td>' + "".join(f'<th scope="col" class="n">{h}</th>' for _, h in heads) + "</tr></thead>", "<tbody>"]
        for label, tok in rows:
            sub = ' class="of"' if label.startswith("from") else ""
            cells = ["–" if c == "present" and tok.startswith(("deg:", "chg:")) else fill(tok.format(c=c)) for c, _ in heads]
            out.append(f'<tr{sub}><th scope="row">{label}</th>' + "".join(f'<td class="n">{v}</td>' for v in cells) + "</tr>")
        out.append("</tbody></table></div>")
        return "\n".join(out)

    paths = [("ssp126", "Low emissions", "SSP1-2.6"), ("ssp245", "Intermediate", "SSP2-4.5"),
             ("ssp370", "High emissions", "SSP3-7.0"), ("ssp585", "Highest emissions", "SSP5-8.5")]  # the IPCC's names for the paths

    def people_chart():
        # Fig. 2: residents in the 100-year flood extent by case, and for 2050 the model runs on each emissions path
        # (10th to 90th percentile, median as a dot). Drawn for the Copernicus run only: FABDEM's figures appear only as text.
        # One series, one hue (--viz, checked with the dataviz palette validator in both colour schemes); labels in the text inks.
        s = rec["cop"]["summary.json"]["summary"]
        case = {c["case"]: c for c in s["cases"]}
        ens = {x["scenario"]: x for x in s["ensemble"]["spread"]}
        if sorted(ens) != [p for p, _, _ in paths]: sys.exit(f"build-cases: the ensemble's paths are not the four this page describes: {sorted(ens)}")
        m2 = lambda v: f"{v / 1e6:.2f}"
        rows = [(None, "Today", "as recorded", case["present"]["gwl_c"], case["present"]["people_flooded"], None, None),
                ("2050", "Central case", f"{case['2050-central']['gwl_c']:.1f} °C", case["2050-central"]["gwl_c"], case["2050-central"]["people_flooded"], None, None)]
        for p, name, code in paths:
            x = ens[p]; q = x["people_flooded"]
            rows.append((None, name, f"{code}, {x['models']} models", x["gwl_c"]["median"], q["median"], q["p10"], q["p90"]))
        rows += [("2100", "Upper case", f"{case['2100-upper']['gwl_c']:.1f} °C", case["2100-upper"]["gwl_c"], case["2100-upper"]["people_flooded"], None, None),
                 (None, "High end", f"{case['high-end']['gwl_c']:.1f} °C", case["high-end"]["gwl_c"], case["high-end"]["people_flooded"], None, None)]
        allv = [v for r in rows for v in r[4:] if v is not None]
        step = 0.2e6; lo = math.floor(min(allv) / step) * step; hi = math.ceil(max(allv) / step) * step; ticks = round((hi - lo) / step)
        x = lambda v: f"{100 * (v - lo) / (hi - lo):.2f}%"
        out = [f'<ol class="rc viz" style="--ticks: {ticks}">']
        table, cur = [], None
        for group, name, small, gwl, mid, p10, p90 in rows:
            if group: out.append(f'  <li class="rc-group">{group}</li>'); cur = group
            span = f", {m2(p10)} to {m2(p90)} million across the model runs (10th to 90th percentile)" if p10 is not None else ""
            say = f"{m2(mid)} million{span}"
            out.append(f'  <li class="rc-row" title="{html.escape(f"{name} ({small}): {say}")}"><span class="rc-lab">{name} <small>{small}</small><span class="vh">: {say}</span></span>'
                       f'<span class="rc-track" aria-hidden="true">'
                       + (f'<span class="rc-bar" style="left:{x(p10)};width:{100 * (p90 - p10) / (hi - lo):.2f}%"></span>' if p10 is not None else "")
                       + f'<span class="rc-dot" style="left:{x(mid)}"></span></span></li>')
            table.append(f'<tr><th scope="row">{name}{f", {cur}" if cur else ""}{f" <small>{small}</small>" if p10 is not None else ""}</th><td class="n">{"–" if name == "Today" else f"{gwl:.1f}"}</td>'
                         f'<td class="n">{m2(mid)}</td><td class="n">{f"{m2(p10)}–{m2(p90)}" if p10 is not None else ""}</td></tr>')
        out.append("</ol>")
        out.append('<div class="rc-axis" aria-hidden="true">' + "".join(f'<span style="left:{100 * i / ticks:.2f}%">{(lo + i * step) / 1e6:.1f}</span>' for i in range(ticks + 1)) + "</div>")
        out.append(f'<p class="rc-axis-t">Millions of people; the axis starts at {lo / 1e6:.1f} million</p>')
        out.append('<details class="tv"><summary>The chart as a table</summary><div class="scroll"><table>'
                   '<thead><tr><th scope="col">Case</th><th scope="col" class="n">Warming, °C</th><th scope="col" class="n">People, millions</th>'
                   '<th scope="col" class="n">Model runs, 10th–90th percentile</th></tr></thead><tbody>')
        out += table
        out.append("</tbody></table></div></details>")
        return "\n".join(out)

    # the six AIDR classes as the record words them, and the short meaning each row of Fig. 3 carries
    short = {"H1": ("generally safe for vehicles, people and buildings", "generally safe"),
             "H2": ("unsafe for small vehicles", "unsafe for small vehicles"),
             "H3": ("unsafe for vehicles, children and the elderly", "unsafe for vehicles, children and the elderly"),
             "H4": ("unsafe for vehicles and people", "unsafe for vehicles and people"),
             "H5": ("unsafe for vehicles and people; all building types vulnerable to structural damage, some less robust "
                    "building types vulnerable to failure", "buildings may be damaged"),
             "H6": ("unsafe for vehicles and people; all building types considered vulnerable to failure", "buildings may fail")}

    def depth_chart():
        # Fig. 3: residents where the sea's 100-year flood stands at each depth (AIDR class, depth only), today and in
        # 2100-upper, deepest at the bottom. Copernicus run only: FABDEM's figures appear only as text. Two steps of the
        # maps' sea blue (--sea-now recedes, --sea-later is full), checked with the dataviz palette validator in both
        # colour schemes; labels in the text inks.
        h = hz["cop"]["hazard_classes"]; cls = h["classes"]
        if [c["class"] for c in cls] != list(short) or any(c["meaning"] != short[c["class"]][0] for c in cls):
            sys.exit("build-cases: the hazard classes are not the six Fig. 3 describes")
        res = {case: {x["class"]: x for x in h["results"][f"{case}/existing"]} for case in ("present", "2100-upper")}
        step = 5000; hi = math.ceil(max(x["people"] for r in res.values() for x in r.values()) / step) * step; ticks = hi // step
        w = lambda v: f"{100 * v / hi:.2f}%"
        span = lambda x: f"{people(x['people_low'])} to {people(x['people_high'])}"
        when = [("present", "now", "Today", "today"), ("2100-upper", "later", f"{case_year('2100-upper')}, upper case", case_year("2100-upper"))]
        out, table, top = [f'<ol class="rc depth" style="--ticks: {ticks}">'], [], 0
        for i, c in enumerate(cls):
            d = c["max_depth_m"]
            band = f"Up to {d:g} m" if top == 0 else f"{top:g}–{d:g} m" if d is not None else f"Over {top:g} m"
            top = d
            if c["class"] == "H3": out.append('  <li class="rc-cut">Class H3 or worse</li>')
            now, later = (res[case][c["class"]] for case, *_ in when)
            say = f"Today, {people(now['people'])} people. In {when[1][3]} in the upper case, {people(later['people'])}."  # ranges: tooltips, table
            lanes = "".join(f'<span class="lane" title="{html.escape(f"{band}, {name.lower() if k == 'now' else name}: {people(x[c["class"]]["people"])} people ({span(x[c["class"]])} across the two population maps)")}">'
                            f'<span class="rc-bar {k}" style="width:{w(x[c["class"]]["people"])}"></span>'
                            + (f'<span class="rc-tag" style="left:{w(x[c["class"]]["people"])}">{tag}</span>' if i == 0 else "") + "</span>"
                            for case, k, name, tag in when for x in [res[case]])
            out.append(f'  <li class="rc-row"><span class="rc-lab">{band} <small>{short[c["class"]][1]}</small><span class="vh">. {say}</span></span>'
                       f'<span class="rc-track" aria-hidden="true">{lanes}</span></li>')
            table.append(f'<tr><th scope="row">{band} <small>{c["class"]}, {short[c["class"]][1]}</small></th>'
                         + "".join(f'<td class="n">{people(res[case][c["class"]]["people"])}</td><td class="n">{span(res[case][c["class"]]).replace(" to ", "–")}</td>' for case, *_ in when) + "</tr>")
        out.append("</ol>")
        out.append('<div class="rc-axis depth" aria-hidden="true">' + "".join(f'<span style="left:{100 * i / ticks:.2f}%">{i * step / 1000:g}</span>' for i in range(ticks + 1)) + "</div>")
        out.append('<p class="rc-axis-t depth">Thousands of people, on the Copernicus terrain</p>')
        out.append('<details class="tv"><summary>The chart as a table</summary><div class="scroll"><table>'
                   '<thead><tr><th scope="col">Depth of the sea’s flood</th><th scope="col" class="n">Today</th><th scope="col" class="n">Across the two maps</th>'
                   f'<th scope="col" class="n">{when[1][2]}</th><th scope="col" class="n">Across the two maps</th></tr></thead><tbody>')
        out += table
        out.append("</tbody></table></div></details>")
        return "\n".join(out)

    case_year = lambda case: f"{value(f'{case}.year'):g}"

    def fill(tok):
        kind, _, keys = tok.partition(":")
        if tok == "provenance": return provenance
        if tok == "spots:noskill": return noskill()
        if tok == "sweep:plateau": return plateau()
        if kind == "img": return image(keys)
        if kind == "src": return source(keys)
        if kind == "fig": return {"cases": cases_table, "people": people_chart, "depth": depth_chart}[keys]()
        if kind == "means":  # a hazard class's meaning, as both records word it
            ms = {next(x["meaning"] for x in h["hazard_classes"]["classes"] if x["class"] == keys) for h in hz.values()}
            if len(ms) != 1: sys.exit(f"build-cases: the records word {keys} differently: {ms}")
            return html.escape(ms.pop())
        vs = sorted({value(k.strip().replace("*", r)) for k in keys.split(",") for r in rec})  # "*": every run
        lo, hi = fmt[kind](vs[0]), fmt[kind](vs[-1])
        if kind == "least" or lo == hi: return lo
        if kind == "about": sys.exit(f"build-cases: {keys} differ by more than 'about' allows: {lo}, {hi}")
        unit = re.search(r"[^\d]*$", hi).group()  # "6.1–7.2 million", "81–93%": the unit once, after the range
        return f"{lo.removesuffix(unit) if unit else lo}–{hi}"

    return "hydrology", fill


def build(slug, fill):
    src = os.path.join("build", "cases", f"{slug}.template.html")
    t = open(src, encoding="utf8").read()
    out = re.sub(r"\{\{([^{}]+)\}\}", lambda m: fill(m.group(1).strip()), t)
    if "{{" in out or "}}" in out: sys.exit(f"build-cases: {src} has a token left unfilled: {', '.join(sorted(set(re.findall(r'{{[^{}]+}}', out))))}")
    os.makedirs(os.path.join("tools", slug), exist_ok=True)
    dst = os.path.join("tools", slug, "index.html")
    open(dst, "w", encoding="utf8").write(out)
    print(f"{dst}: written from {src}")


build(*economic_impact())
build(*hydrology())
