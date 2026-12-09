#!/usr/bin/env python3
"""Builds the docs site into ../docs (GitHub Pages: Settings > Pages > main /docs).

    python3 source/build.py                 build all languages
    python3 source/build.py --check         + fail on broken links / bad translations / missing keys
    python3 source/build.py --report        translation coverage per language and page
    python3 source/build.py --todo hi req   missing keys of one page as JSON (English), to translate
    python3 source/build.py --only en       build one language (faster while writing)

Pages: source/pages/<slug>.txt (format: see dsl.py). Translations: source/i18n/<lang>/<slug>.json
({key: text}), UI strings: source/i18n/<lang>/_ui.json. A missing translation falls back to English.
No dependencies: plain Python 3.8+.
"""
import hashlib
import html
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dsl  # noqa: E402
from siteconf import GROUPS, LANGS, ORDER, REPO  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "docs")
SITE_URL = os.environ.get("SITE_URL", "https://araham7.github.io/expresspp")
# path part of SITE_URL ("/expresspp"), used by 404.html which GitHub Pages serves from any folder
BASE_PATH = "/" + SITE_URL.split("://", 1)[-1].partition("/")[2].strip("/") if "/" in SITE_URL.split("://", 1)[-1] else ""


# ---------------------------------------------------------------- loading
def load_pages():
    pages = {}
    for slug in list(ORDER):
        path = os.path.join(HERE, "pages", slug + ".txt")
        if not os.path.exists(path):  # page not written yet
            print(f"(skipping {slug}: no source/pages/{slug}.txt)")
            ORDER.remove(slug)
            continue
        with open(path, encoding="utf-8") as f:
            pages[slug] = dsl.parse(f.read(), slug)
    return pages


def load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_translations():
    tr = {}
    for code, *_ in LANGS:
        d = os.path.join(HERE, "i18n", code)
        tr[code] = {"_ui": load_json(os.path.join(d, "_ui.json"))}
        for slug in ORDER:
            tr[code][slug] = load_json(os.path.join(d, slug + ".json"))
    return tr


# ---------------------------------------------------------------- inline markup
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def inline(text, links=None):
    """`code`, **bold**, [label](page:slug#anchor | https://...) on escaped text."""
    parts = re.split(r"(`[^`]*`)", text)
    out = []
    for p in parts:
        if p.startswith("`") and p.endswith("`") and len(p) >= 2:
            out.append("<code>" + html.escape(p[1:-1]) + "</code>")
            continue
        e = html.escape(p, quote=False)
        e = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", e)

        def link(m):
            label, target = m.group(1), m.group(2)
            if target.startswith("page:"):
                ref = target[5:]
                slug, _, anchor = ref.partition("#")
                if links is not None:
                    links.append((slug, anchor))
                href = slug + ".html" + ("#" + anchor if anchor else "")
            elif target.startswith("#"):
                if links is not None:
                    links.append(("", target[1:]))
                href = target
            else:
                href = target
            ext = ' rel="noopener"' if href.startswith("http") else ""
            return f'<a href="{html.escape(href)}"{ext}>{label}</a>'

        e = LINK_RE.sub(link, e)
        out.append(e)
    return "".join(out)


_RTL_SKIP = ("code", "pre", "script", "style", "textarea")


def fix_rtl_plusplus(doc):
    """In right-to-left pages the neutral "++" of "C++" / "Express++" next to
    Arabic text is drawn on the wrong side ("++C"). Add an invisible
    left-to-right mark after it, in visible text only (never inside code,
    so copied code stays byte-identical)."""
    parts = re.split(r"(<[^>]+>)", doc)
    depth = 0
    for i, p in enumerate(parts):
        if p.startswith("<"):
            m = re.match(r"<(/?)([a-zA-Z0-9]+)", p)
            if m and m.group(2).lower() in _RTL_SKIP:
                depth += -1 if m.group(1) else (0 if p.endswith("/>") else 1)
            continue
        if depth == 0 and "++" in p:
            parts[i] = re.sub(r"(?<=[A-Za-z0-9])\+\+(?![+‎])", "++‎", p)
    return "".join(parts)


def plain(text):
    text = LINK_RE.sub(r"\1", text)
    return text.replace("`", "").replace("**", "")


# ---------------------------------------------------------------- syntax highlighting
KEYWORDS = {
    "cpp": "auto bool break case catch class const constexpr continue co_await co_return co_yield default delete do "
           "double else enum explicit false for if include inline int long namespace new nullptr operator private "
           "protected public return sizeof static struct switch template this throw true try typename using void "
           "while std size_t int64_t requires concept mutable unsigned char float virtual override noexcept",
    "js": "const let var function return if else for while await async new true false null undefined require class "
          "this throw try catch of in typeof import export from default module",
    "cmake": "cmake_minimum_required project include add_executable add_library target_link_libraries find_package "
             "set if endif list PRIVATE PUBLIC INTERFACE OPTIONAL CONFIG REQUIRED",
    "bash": "cd curl bash git cmake sudo export npm npx node apt mkdir cp",
    "json": "true false null",
}


def highlight(src, lang):
    if lang in ("sig",):
        lang = "cpp"
    kw = set(KEYWORDS.get(lang, "").split())
    if lang in ("text", "out"):
        return html.escape(src)
    if lang in ("bash", "cmake", "env", "ini"):
        comment = r"#[^\n]*"
    elif lang == "json":
        comment = r"(?!x)x"
    elif lang in ("html", "mustache"):
        comment = r"<!--.*?-->|\{\{!.*?\}\}"
    else:
        comment = r"//[^\n]*|/\*.*?\*/"
    if lang == "cpp":
        string = r'R"\((?:.|\n)*?\)"|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
    elif lang == "js":
        string = r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`[^`]*`'
    elif lang in ("bash", "env", "ini"):
        string = r'"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\''
    else:
        string = r'"(?:\\.|[^"\\\n])*"'
    token = re.compile(rf"(?P<c>{comment})|(?P<s>{string})|(?P<n>\b\d[\d.]*[a-z]*\b)|(?P<w>[A-Za-z_][A-Za-z0-9_]*)|(?P<o>.)", re.S)
    out = []
    for m in token.finditer(src):
        t = m.group(0)
        e = html.escape(t)
        if m.group("c"):
            out.append(f'<span class="tc">{e}</span>')
        elif m.group("s"):
            out.append(f'<span class="ts">{e}</span>')
        elif m.group("n"):
            out.append(f'<span class="tn">{e}</span>')
        elif m.group("w"):
            if t in kw:
                out.append(f'<span class="tk">{e}</span>')
            elif lang in ("cpp", "js") and src[m.end():m.end() + 1] == "(":
                out.append(f'<span class="tf">{e}</span>')
            else:
                out.append(e)
        else:
            out.append(e)
    return "".join(out)


LANG_LABEL = {"bash": "terminal", "json": "json", "text": "", "out": "output", "cmake": "CMakeLists.txt",
              "env": ".env", "html": "html", "mustache": "template"}


class Ctx:
    """everything a page render needs"""

    def __init__(self, lang, page, ui, s):
        self.lang, self.page, self.ui, self.s = lang, page, ui, s
        self.toc, self.index, self.links, self.anchors = [], [], [], set()
        self.current = ("", "")

    def t(self, key):
        return self.s[key]

    def label(self, fence):
        lab = fence["opts"].get("label")
        if lab:
            if lab.startswith("@"):
                return self.ui.get("ui.l." + lab[1:], lab[1:])
            return lab
        if fence["lang"] == "js":
            return self.page["meta"].get("nodelabel", "Node.js · Express")
        if fence["lang"] == "cpp":
            return self.page["meta"].get("cpplabel", "C++ · Express++")
        if fence["lang"] == "bash":
            return self.ui.get("ui.l.terminal", "terminal")
        if fence["lang"] == "out":
            return self.ui.get("ui.l.out", "output")
        return LANG_LABEL.get(fence["lang"], fence["lang"])

    def add_index(self, text):
        h, a = self.current
        self.index.append({"h": h, "a": a, "x": plain(text)[:240]})


def code_block(ctx, fence, extra_cls=""):
    lang = fence["lang"]
    head = f'<div class="code-head"><span>{html.escape(ctx.label(fence))}</span></div>'
    cls = "code" + (" " + extra_cls if extra_cls else "")
    side = ""
    if lang == "js":
        side = ' data-side="node"'
    elif lang == "cpp":
        side = ' data-side="cpp"'
    return f'<figure class="{cls}" data-lang="{lang}"{side}>{head}<pre><code>{highlight(fence["src"], lang)}</code></pre></figure>'


def render_seq(ctx, seq, list_tag="ul"):
    out = []
    items = []

    def flush():
        if items:
            out.append(f"<{list_tag}>" + "".join(f"<li>{x}</li>" for x in items) + f"</{list_tag}>")
            items.clear()

    i = 0
    while i < len(seq):
        k, t = seq[i]
        if k == "item":
            items.append(inline(ctx.t(t), ctx.links))
            ctx.add_index(ctx.t(t))
        else:
            flush()
            if k == "text":
                out.append(f"<p>{inline(ctx.t(t), ctx.links)}</p>")
                ctx.add_index(ctx.t(t))
            elif k == "code":
                # a js fence followed directly by a cpp fence = side-by-side comparison
                nxt = seq[i + 1] if i + 1 < len(seq) else None
                if t["lang"] == "js" and nxt and nxt[0] == "code" and nxt[1]["lang"] == "cpp":
                    out.append(f'<div class="compare">{code_block(ctx, t)}{code_block(ctx, nxt[1])}</div>')
                    i += 1
                else:
                    out.append(code_block(ctx, t))
        i += 1
    flush()
    return "".join(out)


def heading(ctx, level, aid, text, sub=False):
    ctx.anchors.add(aid)
    ctx.current = (plain(text), aid)
    ctx.toc.append((aid, plain(text), sub))
    ctx.add_index(text)
    return f'<h{level} id="{aid}"><a class="anchor" href="#{aid}" aria-hidden="true">#</a>{inline(text, ctx.links)}</h{level}>'


def render_api(ctx, b):
    aid = b["id"]
    ctx.anchors.add(aid)
    ctx.current = (b["title"], aid)
    ctx.toc.append((aid, b["title"], True))
    out = [f'<section class="api" id="{aid}">',
           f'<h3 class="api-title"><a class="anchor" href="#{aid}" aria-hidden="true">#</a><code>{html.escape(b["title"])}</code></h3>']
    if b["sig"]:
        out.append(f'<pre class="sig" dir="ltr"><code>{highlight(b["sig"]["src"], "cpp")}</code></pre>')
    for key in b["desc"]:
        out.append(f"<p>{inline(ctx.t(key), ctx.links)}</p>")
        ctx.add_index(b["title"] + " " + ctx.t(key))
    js = [f for f in b["fences"] if f["lang"] == "js"]
    cpp = [f for f in b["fences"] if f["lang"] == "cpp"]
    rest = [f for f in b["fences"] if f["lang"] not in ("js", "cpp")]
    if js and cpp:
        out.append('<div class="compare">' + "".join(code_block(ctx, f) for f in js[:1]) +
                   "".join(code_block(ctx, f) for f in cpp[:1]) + "</div>")
        js, cpp = js[1:], cpp[1:]
    for f in cpp + js + rest:
        out.append(code_block(ctx, f))
    if b["notes"]:
        out.append('<ul class="notes">' + "".join(f"<li>{inline(ctx.t(k), ctx.links)}</li>" for k in b["notes"]) + "</ul>")
        for k in b["notes"]:
            ctx.add_index(ctx.t(k))
    out.append("</section>")
    return "".join(out)


def render_table(ctx, b):
    rows = b["rows"]

    def cell(c):
        kind, v = c
        return inline(ctx.t(v) if kind == "key" else v, ctx.links)

    head = "".join(f"<th>{cell(c)}</th>" for c in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{cell(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
    cls = ' class="num"' if "num" in (b["title"] or "") else ""
    for r in rows[1:]:
        ctx.add_index(" · ".join(plain(ctx.t(v) if k == "key" else v) for k, v in r))
    pre = render_seq(ctx, b["seq"]) if b["seq"] else ""
    return pre + f'<div class="table-wrap"><table{cls}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render_blocks(ctx):
    out = []
    for b in ctx.page["blocks"]:
        k = b["kind"]
        if k == "h2":
            out.append(heading(ctx, 2, b["id"], ctx.t(b["text"])) + render_seq(ctx, b["seq"]))
        elif k == "h3":
            out.append(heading(ctx, 3, b["id"], ctx.t(b["text"]), sub=True) + render_seq(ctx, b["seq"]))
        elif k in ("p", "code"):
            out.append(render_seq(ctx, b["seq"]))
        elif k == "list":
            out.append(render_seq(ctx, b["seq"], "ul"))
        elif k == "ol":
            out.append(render_seq(ctx, b["seq"], "ol"))
        elif k in ("note", "tip", "warn"):
            label = html.escape(ctx.ui.get("ui." + k, k))
            out.append(f'<aside class="note {k}"><p class="note-label">{label}</p>{render_seq(ctx, b["seq"])}</aside>')
        elif k == "compare":
            out.append(render_seq(ctx, b["seq"]))
        elif k == "api":
            out.append(render_api(ctx, b))
        elif k == "table":
            out.append(render_table(ctx, b))
        elif k == "faq":
            ctx.anchors.add(b["id"])
            ctx.current = (plain(ctx.t(b["q"])), b["id"])
            ctx.toc.append((b["id"], plain(ctx.t(b["q"])), False))
            ctx.add_index(ctx.t(b["q"]))
            out.append(f'<details class="faq" id="{b["id"]}" open><summary>{inline(ctx.t(b["q"]), ctx.links)}</summary>'
                       f'{render_seq(ctx, b["seq"])}</details>')
        elif k == "hero":
            texts = [t for kk, t in b["seq"] if kk == "text"]
            code = [t for kk, t in b["seq"] if kk == "code"]
            ctx.add_index(ctx.t(texts[1]))
            term = ""
            if code:
                lines = []
                for ln in code[0]["src"].split("\n"):
                    if ln.startswith("$ "):
                        lines.append('<span class="tp">$</span> ' + html.escape(ln[2:]))
                    else:
                        lines.append('<span class="tg">' + html.escape(ln) + "</span>")
                term = '<pre class="hero-term" aria-label="terminal"><code>' + "\n".join(lines) + "</code></pre>"
            out.append(f'''<section class="hero">
  <p class="eyebrow">C++20 · Drogon · {html.escape(ctx.ui["ui.tagline"])}</p>
  <h1>{inline(ctx.t(texts[0]))}</h1>
  <p class="lead">{inline(ctx.t(texts[1]), ctx.links)}</p>
  <div class="hero-actions">
    <a class="btn primary" href="getting-started.html">{html.escape(ctx.ui["ui.start"])}</a>
    <a class="btn" href="cpp-for-js.html">{html.escape(ctx.ui["ui.newToCpp"])}</a>
    <a class="btn" href="{REPO}/expresspp" rel="noopener">GitHub</a>
  </div>
  {term}
</section>''')
        elif k == "cards":
            cards = []
            for tk, xk, link in b["items"]:
                href = link[5:].replace("#", ".html#") if link.startswith("page:") else link
                if link.startswith("page:") and "#" not in link:
                    href = link[5:] + ".html"
                if link.startswith("page:"):
                    slug, _, anchor = link[5:].partition("#")
                    ctx.links.append((slug, anchor))
                cards.append(f'<a class="card" href="{html.escape(href)}"><span class="card-t">{inline(ctx.t(tk))}</span>'
                             f'<span class="card-x">{inline(ctx.t(xk))}</span></a>')
                ctx.add_index(plain(ctx.t(tk)) + ": " + ctx.t(xk))
            out.append(f'<div class="cards">{"".join(cards)}</div>')
    return "\n".join(out)


# ---------------------------------------------------------------- page shell
def fonts_link(script_font):
    families = ["IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;0,700;1,400", "JetBrains+Mono:wght@400;600"]
    if script_font:
        families.append(script_font.replace(" ", "+") + ":wght@400;500;600;700")
    q = "&".join("family=" + f for f in families)
    return ('<link rel="preconnect" href="https://fonts.googleapis.com">'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{q}&display=swap">')


def page_html(lang_entry, page, ctx, body, nav_titles, pages):
    code, folder, hreflang, native, direction, script_font = lang_entry
    ui, s = ctx.ui, ctx.s
    slug = page["slug"]
    title = s["title"]
    full_title = f"{plain(title)} · Express++" if slug != "index" else "Express++ · " + plain(ui["ui.tagline"])
    desc = plain(s.get("summary", ""))[:200]

    nav = []
    for gid, gkey in GROUPS:
        items = []
        for p in ORDER:
            if pages[p]["meta"].get("group") != gid:
                continue
            cur = ' aria-current="page"' if p == slug else ""
            items.append(f'<li><a href="{p}.html"{cur}>{html.escape(plain(nav_titles[p]))}</a></li>')
        if items:
            nav.append(f'<p class="nav-group">{html.escape(ui[gkey])}</p><ul>{"".join(items)}</ul>')

    opts = "".join(f'<option value="../{l[1]}/{slug}.html"{" selected" if l[0] == code else ""} lang="{l[2]}">{html.escape(l[3])}</option>'
                   for l in LANGS)
    alternates = "".join(f'<link rel="alternate" hreflang="{l[2]}" href="{SITE_URL}/{l[1]}/{slug}.html">' for l in LANGS)
    alternates += f'<link rel="alternate" hreflang="x-default" href="{SITE_URL}/en/{slug}.html">'
    lang_links = " · ".join(f'<a href="../{l[1]}/{slug}.html" lang="{l[2]}">{html.escape(l[3])}</a>' for l in LANGS)

    toc_html = ""
    if ctx.toc and slug != "index":
        lis = "".join(f'<li{" class=sub" if sub else ""}><a href="#{a}">{html.escape(t)}</a></li>' for a, t, sub in ctx.toc)
        toc_html = f'<nav class="toc" aria-label="{html.escape(ui["ui.onThisPage"])}"><p>{html.escape(ui["ui.onThisPage"])}</p><ul>{lis}</ul></nav>'

    i = ORDER.index(slug)
    pn = []
    if i > 0:
        p = ORDER[i - 1]
        pn.append(f'<a class="pn prev" href="{p}.html"><span>{html.escape(ui["ui.prev"])}</span>{html.escape(plain(nav_titles[p]))}</a>')
    if i + 1 < len(ORDER):
        p = ORDER[i + 1]
        pn.append(f'<a class="pn next" href="{p}.html"><span>{html.escape(ui["ui.next"])}</span>{html.escape(plain(nav_titles[p]))}</a>')
    repo = page["meta"].get("repo")
    repo_link = (f'<p class="repo-link"><a href="{REPO}/{repo}" rel="noopener">{html.escape(ui["ui.source"])}: github.com/Araham7/{repo}</a></p>'
                 if repo else "")
    head = ""
    if slug != "index":
        head = f'<h1 dir="auto">{inline(title)}</h1>'
        if s.get("summary"):
            head += f'<p class="lead">{inline(s["summary"], ctx.links)}</p>'
    untranslated = ""
    if ctx.missing and code != "en":
        untranslated = f'<aside class="note warn"><p>{html.escape(ui.get("ui.partial", "Parts of this page are not translated yet."))}</p></aside>'

    return f'''<!DOCTYPE html>
<html lang="{hreflang}" dir="{direction}" data-lang="{code}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(full_title)}</title>
<meta name="description" content="{html.escape(desc)}">
<meta property="og:title" content="{html.escape(full_title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta name="theme-color" content="#0b5c58">
<link rel="icon" href="../assets/logo.svg" type="image/svg+xml">
{alternates}
{fonts_link(script_font)}
<link rel="stylesheet" href="../assets/style.css">
<script>try{{var t=localStorage.getItem("xpp-theme");if(t)document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
</head>
<body>
<a class="skip" href="#main">{html.escape(ui["ui.skip"])}</a>
<header class="top">
  <button class="menu-btn" type="button" aria-controls="sidebar" aria-expanded="false">{html.escape(ui["ui.menu"])}</button>
  <a class="brand" href="index.html"><img src="../assets/logo.svg" alt="" width="28" height="28"><span dir="ltr">Express<b>++</b></span></a>
  <div class="search" role="search">
    <label class="sr" for="q">{html.escape(ui["ui.search"])}</label>
    <input id="q" type="search" placeholder="{html.escape(ui["ui.searchPlaceholder"])}" autocomplete="off" data-empty="{html.escape(ui["ui.noResults"])}">
    <ul id="results" class="results" hidden></ul>
  </div>
  <label class="sr" for="lang">{html.escape(ui["ui.language"])}</label>
  <select id="lang" class="lang">{opts}</select>
  <button id="theme" class="theme" type="button" aria-label="{html.escape(ui["ui.theme"])}" title="{html.escape(ui["ui.theme"])}"><span aria-hidden="true">◐</span></button>
</header>
<div class="layout{"" if toc_html else " no-toc"}">
  <nav id="sidebar" class="sidebar" aria-label="{html.escape(ui["ui.docs"])}">{"".join(nav)}</nav>
  <main id="main" class="content{" home" if slug == "index" else ""}">
    {head}
    {untranslated}
    {body}
    {repo_link}
    <div class="prevnext">{"".join(pn)}</div>
  </main>
  {toc_html}
</div>
<footer class="foot">
  <p class="langs">{lang_links}</p>
  <p>{inline(ui["ui.notAffiliated"])}</p>
  <p>{inline(ui["ui.madeBy"])} · <a href="{REPO}" rel="noopener">github.com/Araham7</a></p>
</footer>
<script src="../assets/app.js" data-copy="{html.escape(ui["ui.copy"])}" data-copied="{html.escape(ui["ui.copied"])}"></script>
</body>
</html>
'''


def root_index(uis):
    links = "".join(
        f'<li><a href="{l[1]}/index.html" lang="{l[2]}" dir="{l[4]}"><b>{html.escape(l[3])}</b><span>{html.escape(plain(uis[l[0]]["ui.tagline"]))}</span></a></li>'
        for l in LANGS)
    table = {l[2].split("-")[0].lower(): l[1] for l in LANGS}
    table["hi"] = "hi"
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Express++ docs</title>
<meta name="description" content="Node.js-style backends in C++20: Express++, Nevla, axiospp, socketiopp, bullmqpp, nodemailerpp, nodemonpp, cpp-telegram-bot-api and the expresspp CLI.">
<link rel="icon" href="assets/logo.svg" type="image/svg+xml">
{"".join(f'<link rel="alternate" hreflang="{l[2]}" href="{SITE_URL}/{l[1]}/index.html">' for l in LANGS)}
{fonts_link(None)}
<link rel="stylesheet" href="assets/style.css">
<script>
(function () {{
  var map = {json.dumps(table)};
  var saved = null;
  try {{ saved = localStorage.getItem("xpp-lang"); }} catch (e) {{}}
  var pick = saved;
  if (!pick) {{
    var prefs = navigator.languages || [navigator.language || "en"];
    for (var i = 0; i < prefs.length && !pick; i++) {{
      var p = (prefs[i] || "").toLowerCase();
      if (map[p.split("-")[0]]) pick = map[p.split("-")[0]];
    }}
  }}
  if (pick && location.search.indexOf("stay") < 0) location.replace(pick + "/index.html");
}})();
</script>
</head>
<body class="root-picker">
<main class="picker">
  <img src="assets/logo.svg" alt="" width="56" height="56">
  <h1>Express<b>++</b></h1>
  <p>Choose your language</p>
  <ul>{links}</ul>
</main>
</body>
</html>
'''


NOT_FOUND = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found · Express++</title><link rel="stylesheet" href="{BASE_PATH}/assets/style.css"></head>
<body class="root-picker"><main class="picker"><h1>404</h1><p>This page does not exist.</p>
<p><a class="btn primary" href="{BASE_PATH}/">Express++ docs</a></p></main></body></html>
'''

LOGO = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0b5c58"/><path d="M12 16h19v6H19v6h11v6H19v6h12v6H12z" fill="#f4f6f8"/><path d="M40 24h4v6h6v4h-6v6h-4v-6h-6v-4h6z" fill="#f2a541"/><path d="M49 37h3v4h4v3h-4v4h-3v-4h-4v-3h4z" fill="#f2a541"/></svg>
'''


# ---------------------------------------------------------------- checks
def check_translation(en, tr):
    """problems with one translated string"""
    probs = []
    if en.count("`") != tr.count("`"):
        probs.append("backticks differ")
    else:
        a = re.findall(r"`[^`]*`", en)
        b = re.findall(r"`[^`]*`", tr)
        if sorted(a) != sorted(b):
            probs.append("`code` changed: " + ", ".join(sorted(set(a) - set(b)))[:120])
    la = sorted(t for _, t in LINK_RE.findall(en))
    lb = sorted(t for _, t in LINK_RE.findall(tr))
    if la != lb:
        probs.append("link targets differ")
    if tr.count("**") % 2:
        probs.append("odd number of **")
    return probs


def coverage(pages, trs):
    rep = {}
    for code, *_ in LANGS:
        if code == "en":
            continue
        rows = {}
        for slug in ORDER:
            keys = pages[slug]["strings"]
            t = trs[code][slug]
            have = sum(1 for k in keys if k in t)
            rows[slug] = (have, len(keys))
        rep[code] = rows
    return rep


def main():
    args = sys.argv[1:]
    pages = load_pages()
    trs = load_translations()

    if args and args[0] == "--todo":
        code, slug = args[1], args[2]
        t = trs[code][slug]
        todo = {k: v for k, v in pages[slug]["strings"].items() if k not in t}
        print(json.dumps(todo, ensure_ascii=False, indent=1))
        return
    if args and args[0] == "--report":
        rep = coverage(pages, trs)
        total_keys = sum(len(p["strings"]) for p in pages.values())
        words = sum(len(plain(v).split()) for p in pages.values() for v in p["strings"].values())
        print(f"English: {len(pages)} pages, {total_keys} strings, ~{words} words")
        for code, rows in rep.items():
            have = sum(a for a, b in rows.values())
            tot = sum(b for a, b in rows.values())
            done = [s for s, (a, b) in rows.items() if a == b]
            print(f"{code:9} {have:5}/{tot} ({100 * have // max(tot, 1)}%)  pages done: {len(done)}/{len(rows)}")
            if "-v" in args:
                print("          missing:", " ".join(f"{s}({b - a})" for s, (a, b) in rows.items() if a < b))
        return

    only = None
    if "--only" in args:
        only = args[args.index("--only") + 1]
    strict = "--check" in args

    problems = []
    en_ui = trs["en"]["_ui"]
    uis = {}
    for code, *_ in LANGS:
        ui = dict(en_ui)
        ui.update(trs[code]["_ui"])
        uis[code] = ui
        for k in en_ui:
            if k not in trs[code]["_ui"]:
                problems.append(f"{code}/_ui: missing {k}")
        for slug in ORDER:
            en = pages[slug]["strings"]
            for k, v in trs[code][slug].items():
                if k not in en:
                    problems.append(f"{code}/{slug}: unknown key {k}")
                elif code != "en":
                    for p in check_translation(en[k], v):
                        problems.append(f"{code}/{slug}: {k}: {p}")

    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "assets"))
    for f in ("style.css", "app.js"):
        shutil.copy(os.path.join(HERE, "assets", f), os.path.join(OUT, "assets", f))
    with open(os.path.join(OUT, "assets", "logo.svg"), "w") as f:
        f.write(LOGO)

    count = 0
    all_anchors = {}
    all_links = []
    missing_total = {}
    for entry in LANGS:
        code, folder = entry[0], entry[1]
        if only and code != only:
            continue
        os.makedirs(os.path.join(OUT, folder))
        ui = uis[code]
        nav_titles = {}
        merged = {}
        for slug in ORDER:
            s = dict(pages[slug]["strings"])
            tr = trs[code][slug] if code != "en" else {}
            s.update(tr)
            merged[slug] = (s, [k for k in pages[slug]["strings"] if k not in tr] if code != "en" else [])
            nav_titles[slug] = s.get("nav", s.get("title", slug))
        index = []
        for slug in ORDER:
            s, missing = merged[slug]
            missing_total[code] = missing_total.get(code, 0) + len(missing)
            ctx = Ctx(code, pages[slug], ui, s)
            ctx.missing = missing
            body = render_blocks(ctx)
            for e in ctx.index:
                index.append({"t": plain(nav_titles[slug]), "h": e["h"] or plain(nav_titles[slug]),
                              "u": slug + ".html" + ("#" + e["a"] if e["a"] else ""), "x": e["x"]})
            if code == "en" or only:
                all_anchors[slug] = ctx.anchors
                all_links.extend((slug, a, b) for a, b in ctx.links)
            out_html = page_html(entry, pages[slug], ctx, body, nav_titles, pages)
            if entry[4] == "rtl":
                out_html = fix_rtl_plusplus(out_html)
            with open(os.path.join(OUT, folder, slug + ".html"), "w", encoding="utf-8") as f:
                f.write(out_html)
            count += 1
        with open(os.path.join(OUT, folder, "search.json"), "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, separators=(",", ":"))

    for src, slug, anchor in all_links:
        target = slug or src
        if target not in all_anchors:
            problems.append(f"en/{src}: link to unknown page {target!r}")
        elif anchor and anchor not in all_anchors[target]:
            problems.append(f"en/{src}: link to unknown anchor {target}#{anchor}")

    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(root_index(uis))
    with open(os.path.join(OUT, "404.html"), "w", encoding="utf-8") as f:
        f.write(NOT_FOUND.replace("{BASE_PATH}", BASE_PATH))
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    with open(os.path.join(OUT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for l in LANGS:
            for slug in ORDER:
                f.write(f"  <url><loc>{SITE_URL}/{l[1]}/{slug}.html</loc></url>\n")
        f.write("</urlset>\n")
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")

    problems.sort(key=lambda p: not p.startswith("en/"))
    for p in problems[:80]:
        print("⚠ " + p)
    if len(problems) > 80:
        print(f"... and {len(problems) - 80} more")
    miss = ", ".join(f"{c}:{n}" for c, n in missing_total.items() if n)
    print(f"✔ {count} pages -> {OUT}" + (f"   (untranslated strings: {miss})" if miss else ""))
    if strict and (problems or any(missing_total.values())):
        sys.exit(1)


if __name__ == "__main__":
    main()
