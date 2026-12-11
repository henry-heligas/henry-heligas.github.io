#!/usr/bin/env python3
"""Make the public pages from the drafts.

Every *.draft.html in the site is the full page and stays on this machine
(.gitignore keeps drafts out of the public repository). This writes the page
beside it without the held parts:

  <!--HOLD--> ... <!--/HOLD-->   removed
  <!--LAUNCH ... -->             its content is put on the page
  <!--UNDER-CONSTRUCTION-->      everything from here to the end of its section
                                 becomes one line, "Under construction."
  <!--NOT-PUBLISHED-->           no public page is written, and an old one is deleted

It stops if a public page would still carry an unconfirmed fact or a link to a draft, or
names a licensed profession or its services in a sentence the owner has not waived (see WAIVERS).
It then writes sitemap.xml: every public page, built here or by the other builders
(the atlas, Catchment), except the ones still under construction.
Run from the site root:  python3 build/launch.py
"""
import glob, html, os, re, subprocess, sys
out, withheld, building = [], [], set()
for src in sorted(glob.glob("**/*.draft.html", recursive=True)):
    s = open(src, encoding="utf8").read()
    dst = src.replace(".draft.html", ".html")
    if "<!--NOT-PUBLISHED-->" in s:
        if os.path.exists(dst): os.remove(dst)
        withheld.append(dst); continue
    if s.count("<!--HOLD-->") != s.count("<!--/HOLD-->"): sys.exit(f"{src}: unbalanced HOLD markers")
    # A page marked <!--UNDER-CONSTRUCTION--> keeps its heading and lead; the rest of that section waits.
    uc = "<!--UNDER-CONSTRUCTION-->" in s
    if uc:
        building.add(dst)
        s, n = re.subn(r"<!--UNDER-CONSTRUCTION-->.*?(?=[ \t]*</section>)", '        <p class="lead">Under construction.</p>\n', s, count=1, flags=re.S)
        if n != 1: sys.exit(f"{src}: no </section> after the under-construction marker")
    held = s.count("<!--HOLD-->")
    s = re.sub(r"<!--HOLD-->.*?<!--/HOLD-->", "", s, flags=re.S)
    s = re.sub(r"<!--LAUNCH (.*?) -->", r"\1", s, flags=re.S)
    dst = src.replace(".draft.html", ".html")
    open(dst, "w", encoding="utf8").write(s)
    out.append((dst, held))
bad = []
for f in glob.glob("**/*.html", recursive=True):
    if f.endswith(".draft.html") or f.startswith(("build/", "node_modules/")): continue
    s = open(f, encoding="utf8").read()
    if 'class="todo"' in s: bad.append(f"{f}: unconfirmed fact still marked")
    for w in withheld:
        if os.path.relpath(w, os.path.dirname(f) or ".").removesuffix("index.html") in re.findall(r'href="([^"#]*)"', s): bad.append(f"{f}: links to {w}, which is not published")
    if "draft.html" in s: bad.append(f"{f}: links to a draft")
    if "<!--HOLD" in s or "<!--LAUNCH" in s or "<!--UNDER" in s or "<!--/HOLD" in s: bad.append(f"{f}: hold marker left in")
# The owner holds no professional licence: no public page may seem to advertise the services of a licensed profession
# or give the owner its title. Every visible use of a term in PROFESSIONS stops the launch unless the owner has waived
# that exact sentence on that page. Only the owner adds a waiver: one line, "page<TAB>sentence", in WAIVERS, a file
# that stays on this machine. A changed sentence needs a new waiver.
# definition: professions licensed in Illinois whose titles or services a page could seem to offer (architecture,
# landscape architecture, engineering, land surveying, law, public accounting, real estate appraisal and brokerage,
# investment advice), and the planners' certificate (AICP). Planner and economist are not licensed titles.
PROFESSIONS = (r"\b(?:architect\w*|engineer\w*|surveyor\w*|land survey\w*|attorney\w*|lawyer\w*"
               r"|legal (?:advice|services|counsel)|accountant\w*|CPA|certified public|appraiser\w*|real estate apprais\w*"
               r"|real estate broker\w*|realtor\w*|financial advis\w*|investment advis\w*|licensed professional\w*"
               r"|AICP|certified planner\w*|professional planner\w*|P\.E\.)")
WAIVERS = "build/architect-waivers.txt"
BLOCK = r"</?(?:p|h[1-6]|li|ul|ol|div|section|article|header|footer|nav|main|aside|figure|figcaption|table|tr|td|th|dl|dt|dd|blockquote|title|br|hr)\b[^>]*>"
def profession_sentences(page):
    """Each visible sentence of a page, or attribute text a reader or a link preview shows, that names a profession."""
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    shown = re.findall(r'\b(?:content|alt|title|aria-label)="([^"]*)"', s)
    s = re.sub(r"<[^>]+>", "", re.sub(BLOCK, "\n", s, flags=re.I))
    for chunk in s.split("\n") + shown:
        for sentence in re.split(r"(?<=[.!?])(?<!\b[A-Z]\.)\s+", " ".join(html.unescape(chunk).split())):
            if re.search(PROFESSIONS, sentence, re.I): yield sentence
public = [f for f in sorted(glob.glob("**/*.html", recursive=True))
          if not f.endswith(".draft.html") and not f.startswith(("build/", "node_modules/"))]
try:  # pages git ignores (work/ drafts of project pages) are never published
    ignored = set(subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(public),
                                 capture_output=True, text=True).stdout.splitlines())
except OSError:
    ignored = set()
waived = set()
if os.path.exists(WAIVERS):
    for line in open(WAIVERS, encoding="utf8"):
        if line.strip() and not line.startswith("#"):
            page, _, sentence = line.rstrip("\n").partition("\t")
            waived.add((page, " ".join(sentence.split())))
unwaived = [f"{f}\t{s}" for f in public if f not in ignored
            for s in profession_sentences(open(f, encoding="utf8").read()) if (f, s) not in waived]
if unwaived:
    bad.append(f"a licensed profession named without the owner's waiver. Only the owner may waive a use, by adding its line "
               f"to {WAIVERS}:\n    " + "\n    ".join(unwaived))
if bad: sys.exit("launch.py: not publishable\n  " + "\n  ".join(bad))
for dst, held in out: print(f"{dst}: written, {held} part(s) held back")
for w in withheld: print(f"{w}: not published")
# So a waiver the owner did not write shows up: how many were read, and when the file last changed.
if os.path.exists(WAIVERS):
    changed = __import__("datetime").datetime.fromtimestamp(os.path.getmtime(WAIVERS)).strftime("%Y-%m-%d %H:%M")
    print(f"{WAIVERS}: {len(waived)} waiver(s) read, file last changed {changed}")
else:
    print(f"{WAIVERS}: no waivers")
# The sitemap: every public page (a folder's index.html), whoever built it, except pages under construction.
pages = sorted(f for f in glob.glob("**/index.html", recursive=True)
               if not f.startswith(("build/", "node_modules/", "work/")) and f not in building)
urls = ["https://henryheligas.us/" + f.removesuffix("index.html") for f in pages]
open("sitemap.xml", "w", encoding="utf8").write(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls) + "</urlset>\n")
print(f"sitemap.xml: {len(urls)} pages")
