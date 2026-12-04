#!/usr/bin/env python3
"""Make the public pages from the drafts.

Every *.draft.html in the site is the full page and stays on this machine
(.gitignore keeps drafts out of the public repository). This writes the page
beside it without the held parts:

  <!--HOLD--> ... <!--/HOLD-->   removed
  <!--LAUNCH ... -->             its content is put on the page
  <!--UNDER-CONSTRUCTION-->      everything from here to the end of its section
                                 becomes one line, "Under construction."

It stops if a public page would still carry an unconfirmed fact or a link to a draft.
Run from the site root:  python3 build/launch.py
"""
import glob, re, sys
out = []
for src in sorted(glob.glob("**/*.draft.html", recursive=True)):
    s = open(src, encoding="utf8").read()
    if s.count("<!--HOLD-->") != s.count("<!--/HOLD-->"): sys.exit(f"{src}: unbalanced HOLD markers")
    # A page marked <!--UNDER-CONSTRUCTION--> keeps its heading and lead; the rest of that section waits.
    uc = "<!--UNDER-CONSTRUCTION-->" in s
    if uc:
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
    if "draft.html" in s: bad.append(f"{f}: links to a draft")
    if "<!--HOLD" in s or "<!--LAUNCH" in s or "<!--UNDER" in s or "<!--/HOLD" in s: bad.append(f"{f}: hold marker left in")
if bad: sys.exit("launch.py: not publishable\n  " + "\n  ".join(bad))
for dst, held in out: print(f"{dst}: written, {held} part(s) held back")
