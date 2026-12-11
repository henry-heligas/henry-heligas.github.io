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

It stops if a token is left unfilled, if the records are not committed, or if a record fails its checks.

  python3 build/build-cases.py [--impact-study ~/code/impact-sample-buffalo-gap]

Run from the site root, before build/launch.py (which writes the sitemap).
"""
import argparse, glob, html, json, math, os, re, subprocess, sys
from datetime import datetime

ap = argparse.ArgumentParser()
ap.add_argument("--impact-study", default=os.path.expanduser("~/code/impact-sample-buffalo-gap"))
args = ap.parse_args()


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout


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


def build(slug, fill):
    src = os.path.join("build", "cases", f"{slug}.template.html")
    t = open(src, encoding="utf8").read()
    out = re.sub(r"\{\{([^{}]+)\}\}", lambda m: fill(m.group(1).strip()), t)
    if "{{" in out or "}}" in out: sys.exit(f"build-cases: {src} has a token left unfilled")
    os.makedirs(os.path.join("tools", slug), exist_ok=True)
    dst = os.path.join("tools", slug, "index.html")
    open(dst, "w", encoding="utf8").write(out)
    print(f"{dst}: written from {src}")


build(*economic_impact())
