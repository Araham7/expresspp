"""Parser for the page files in source/pages/*.txt.

A page file:

    title: Request (req)          <- translatable (key "title")
    nav: req                      <- translatable, sidebar label (default: title)
    summary: One line ...         <- translatable (key "summary"), shown under the title + meta description
    group: core                   <- sidebar group (site.GROUPS)
    repo: expresspp               <- "source" link at the bottom
    check: handler                <- default compile harness for ```cpp blocks (see verify.py)
    nodelabel: Node.js · Express  <- header of the Node column in comparisons (not translated)
    cpplabel: C++ · Express++

    :: h2 basics
    Basics

    :: p intro
    A paragraph. `code`, **bold**, [link](page:req#req-param).

    Second paragraph (key intro.2).

    - a list item (key intro.i1)
    ```cpp check=main
    int main() {}
    ```

    :: api param | req.param(name, def)
    ```sig
    std::string param(const std::string &name, const std::string &def = "") const
    ```
    Description (key param.d1). More paragraphs: param.d2 ...
    - note (key param.n1)
    ```js
    req.params.id
    ```
    ```cpp
    req.param("id")
    ```

Section kinds: h2 h3 p note tip warn list ol compare api table faq code hero cards packages.
Fence options after the language: check=<harness>|none, label=<text>, out=<expected output>, prelude=<name>.
"""
import re

TEXT_KINDS = {"h2", "h3", "p", "note", "tip", "warn", "list", "ol", "compare", "api", "faq", "code",
              "table", "hero", "cards", "packages"}
HEADER_TRANSLATABLE = ("title", "nav", "summary")


class PageError(Exception):
    pass


def parse_fence_info(info):
    parts = info.split()
    lang = parts[0] if parts else "text"
    opts = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            opts[k] = v.replace("_", " ") if k == "label" else v
        else:
            opts[p] = True
    return lang, opts


def tokenize(lines, start_line):
    """lines of one section body -> tokens: ("text", str), ("item", str), ("code", fence), ("row", [cells])"""
    toks = []
    i = 0
    para = []

    def flush():
        if para:
            toks.append(("text", " ".join(s.strip() for s in para)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            lang, opts = parse_fence_info(line[3:].strip())
            body = []
            i += 1
            fence_line = start_line + i
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            if i >= len(lines):
                raise PageError(f"line {fence_line}: unclosed ``` fence")
            toks.append(("code", {"lang": lang, "opts": opts, "src": "\n".join(body), "line": fence_line}))
            i += 1
            continue
        if not line.strip():
            flush()
        elif line.startswith("- "):
            flush()
            item = [line[2:]]
            while i + 1 < len(lines) and lines[i + 1].startswith("  ") and lines[i + 1].strip():
                i += 1
                item.append(lines[i].strip())
            toks.append(("item", " ".join(s.strip() for s in item)))
        elif line.startswith("|"):
            flush()
            row = line.strip()
            row = row[1:] if row.startswith("|") else row
            row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row)]
            if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                toks.append(("row", cells))
        else:
            para.append(line)
        i += 1
    flush()
    return toks


def is_code_only(cell):
    """table cells that are only `code` / numbers / symbols are not translated"""
    rest = re.sub(r"`[^`]*`", "", cell)
    return not re.search(r"[A-Za-z\u0080-￿]{2,}", rest)


def parse(text, slug):
    lines = text.split("\n")
    meta = {}
    i = 0
    while i < len(lines) and lines[i].strip():
        m = re.match(r"^([a-z]+):\s*(.*)$", lines[i])
        if not m:
            raise PageError(f"{slug}:{i + 1}: bad header line: {lines[i]!r}")
        meta[m.group(1)] = m.group(2).strip()
        i += 1
    strings = {}
    for k in HEADER_TRANSLATABLE:
        if k in meta:
            strings[k] = meta[k]
    if "nav" not in strings and "title" in strings:
        strings["nav"] = strings["title"]

    # split into sections
    sections = []
    cur = None
    in_fence = False
    for n in range(i, len(lines)):
        line = lines[n]
        if line.startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith(":: "):
            head = line[3:]
            title = None
            if " | " in head:
                head, title = head.split(" | ", 1)
            parts = head.split()
            kind = parts[0]
            sid = parts[1] if len(parts) > 1 else None
            if kind not in TEXT_KINDS:
                raise PageError(f"{slug}:{n + 1}: unknown section kind {kind!r}")
            cur = {"kind": kind, "id": sid, "title": title, "lines": [], "line": n + 1}
            sections.append(cur)
        elif cur is not None:
            cur["lines"].append(line)
        elif line.strip():
            raise PageError(f"{slug}:{n + 1}: text before the first :: section")

    blocks = []
    ids = set()

    def addkey(k, v):
        if k in strings:
            raise PageError(f"{slug}: duplicate key {k}")
        strings[k] = v
        return k

    for sec in sections:
        kind, sid = sec["kind"], sec["id"]
        if kind not in ("code", "hero", "packages") and not sid:
            raise PageError(f"{slug}:{sec['line']}: section {kind} needs an id")
        if sid:
            if sid in ids:
                raise PageError(f"{slug}:{sec['line']}: duplicate id {sid}")
            ids.add(sid)
        toks = tokenize(sec["lines"], sec["line"])
        b = {"kind": kind, "id": sid, "line": sec["line"], "title": sec["title"]}
        if kind in ("h2", "h3"):
            texts = [t for k, t in toks if k == "text"]
            if len(texts) != 1:
                raise PageError(f"{slug}:{sec['line']}: {kind} needs exactly one line of text")
            b["text"] = addkey(sid, texts[0])
            b["seq"] = [("code", t) for k, t in toks if k == "code"]   # code right after a heading
        elif kind == "api":
            b.update(desc=[], notes=[], fences=[], sig=None, seq=[])
            nd = nn = 0
            for k, t in toks:
                if k == "text":
                    nd += 1
                    key = addkey(f"{sid}.d{nd}", t)
                    b["desc"].append(key)
                    b["seq"].append(("text", key))
                elif k == "item":
                    nn += 1
                    b["notes"].append(addkey(f"{sid}.n{nn}", t))
                elif k == "code":
                    if t["lang"] == "sig":
                        b["sig"] = t
                    else:
                        b["fences"].append(t)
            if not b["title"]:
                raise PageError(f"{slug}:{sec['line']}: api needs ':: api id | title'")
        elif kind == "table":
            rows = []
            r = 0
            for k, t in toks:
                if k != "row":
                    continue
                row = []
                for c, cell in enumerate(t):
                    if is_code_only(cell):
                        row.append(("raw", cell))
                    else:
                        row.append(("key", addkey(f"{sid}.r{r}c{c}", cell)))
                rows.append(row)
                r += 1
            b["rows"] = rows
            b["seq"] = []
            nt = 0
            for k, t in toks:
                if k == "text":
                    nt += 1
                    b["seq"].append(("text", addkey(sid if nt == 1 else f"{sid}.{nt}", t)))
        elif kind == "faq":
            seq = []
            nt = 0
            q = None
            for k, t in toks:
                if k == "text" and q is None:
                    q = addkey(f"{sid}.q", t)
                elif k == "text":
                    nt += 1
                    seq.append(("text", addkey(f"{sid}.a{nt}", t)))
                elif k == "item":
                    nt += 1
                    seq.append(("item", addkey(f"{sid}.a{nt}", t)))
                elif k == "code":
                    seq.append(("code", t))
            if q is None:
                raise PageError(f"{slug}:{sec['line']}: faq needs a question")
            b["q"], b["seq"] = q, seq
        elif kind == "cards":
            # items: "- Title :: text :: page:slug"
            b["items"] = []
            for n, (k, t) in enumerate(toks, 1):
                if k != "item":
                    continue
                parts = [p.strip() for p in t.split("::")]
                if len(parts) != 3:
                    raise PageError(f"{slug}:{sec['line']}: cards item needs 'title :: text :: link'")
                b["items"].append((addkey(f"{sid}.t{n}", parts[0]), addkey(f"{sid}.x{n}", parts[1]), parts[2]))
        else:
            seq = []
            nt = ni = 0
            for k, t in toks:
                if k == "text":
                    nt += 1
                    key = sid if nt == 1 else f"{sid}.{nt}"
                    if kind == "code":
                        raise PageError(f"{slug}:{sec['line']}: text inside a code section")
                    seq.append(("text", addkey(key, t)))
                elif k == "item":
                    ni += 1
                    seq.append(("item", addkey(f"{sid}.i{ni}", t)))
                elif k == "code":
                    seq.append(("code", t))
                elif k == "row":
                    raise PageError(f"{slug}:{sec['line']}: table row outside a table section")
            b["seq"] = seq
        blocks.append(b)
    return {"slug": slug, "meta": meta, "blocks": blocks, "strings": strings}


def fences(page):
    """every code fence of a page (for verify.py)"""
    for b in page["blocks"]:
        if b["kind"] == "api":
            for f in b["fences"]:
                yield b, f
        for k, t in b.get("seq", []):
            if k == "code":
                yield b, t
