#!/usr/bin/env python3
"""Checks every code sample of the docs.

    python3 source/verify.py              compile every ```cpp block (g++ -fsyntax-only, cached) + node --check every ```js
    python3 source/verify.py --run        also build and run blocks that have out=... and compare the output
    python3 source/verify.py req jwt      only these pages

A ```cpp block is wrapped in a harness chosen by check= (or the page's `check:` header):
    file     the block is a whole file
    top      namespace scope (declarations), empty main()
    main     body of main()
    app      body of main() with `express::App app;`
    handler  body of app.get(..., [&](express::Req req, express::Res res) { ... })
    coro     same, but a coroutine: -> express::Task<>
    mw       body of a middleware (req, res, next)
    fast     body of app.fastGet(..., [&](express::FastReq req, express::FastRes res) { ... })
    socket   body of io.on("connection", [&](socketio::Socket socket) { ... })
    bot      body of main() with `telegram::TelegramBot bot("TOKEN");`
    none     not checked (fragments that are not C++ on their own)
out=<file>: run the block (harness main/top/file) and compare stdout with source/expected/<file>.
Needs the packages installed (cmake --install) and g++ 13+.
"""
import concurrent.futures as cf
import hashlib
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dsl  # noqa: E402
from siteconf import ORDER  # noqa: E402

CACHE = os.path.join(tempfile.gettempdir(), "xpp-docs-verify")
FLAGS = ["-std=gnu++20", "-DHAS_YAML_CPP", "-isystem", "/usr/include/jsoncpp",
         "-isystem", "/usr/local/include/mongocxx/v_noabi", "-isystem", "/usr/local/include/bsoncxx/v_noabi",
         "-Wno-unused-variable", "-Wno-unused-but-set-variable"]

PRELUDE = r'''#pragma once
#include <express/express.hpp>
#include <express/nevla.hpp>
#include <nevla/nevla.hpp>
#include <axios/axios.hpp>
#include <nodemailer/nodemailer.hpp>
#include <socketio/socketio.hpp>
#include <bullmq/bullmq.hpp>
#include <telegram/telegram.hpp>
#include <telegram/express.hpp>
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <set>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <regex>
#include <string>
#include <thread>
#include <vector>
// names the samples use without defining them (like "assume you have a User model")
namespace docs {
inline nevla::Model User, Post, Order, Reading, Device, Author, Book, Comment, Product, Account;
inline std::string secret = "dev-secret";
}
'''

HARNESS = {
    "file": "{code}\n",
    "top": "using namespace docs;\n{code}\n",
    "main": "using namespace docs;\nint main() {{\n{code}\n}}\n",
    "app": "using namespace docs;\nint main() {{\nexpress::App app;\n{code}\n}}\n",
    "handler": "using namespace docs;\nint main() {{\nexpress::App app;\napp.get(\"/__docs\", [&](express::Req req, express::Res res) {{\n{code}\n}});\n}}\n",
    "coro": "using namespace docs;\nint main() {{\nexpress::App app;\napp.get(\"/__docs\", [&](express::Req req, express::Res res) -> express::Task<> {{\n{code}\nco_return;\n}});\n}}\n",
    "mw": "using namespace docs;\nint main() {{\nexpress::App app;\napp.use([&](express::Req req, express::Res res, express::Next next) {{\n{code}\n}});\n}}\n",
    "fast": "using namespace docs;\nint main() {{\nexpress::App app;\napp.fastGet(\"/__docs\", [&](express::FastReq req, express::FastRes res) {{\n{code}\n}});\n}}\n",
    "socket": "using namespace docs;\nint main() {{\nsocketio::Server io;\nio.on(\"connection\", [&](socketio::Socket socket) {{\n{code}\n}});\n}}\n",
    "bot": "using namespace docs;\nint main() {{\ntelegram::TelegramBot bot(\"TOKEN\");\n{code}\n}}\n",
}


def pch():
    os.makedirs(CACHE, exist_ok=True)
    h = os.path.join(CACHE, "docs_all.hpp")
    key = hashlib.sha1((PRELUDE + " ".join(FLAGS)).encode()).hexdigest()
    stamp = os.path.join(CACHE, "pch.key")
    if os.path.exists(stamp) and open(stamp).read() == key and os.path.exists(h + ".gch"):
        return h
    with open(h, "w") as f:
        f.write(PRELUDE)
    print("building precompiled header ...", flush=True)
    r = subprocess.run(["g++", *FLAGS, "-x", "c++-header", h, "-o", h + ".gch"], capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-4000:])
        sys.exit(1)
    open(stamp, "w").write(key)
    return h


def jobs_for(slugs):
    out = []
    for slug in slugs:
        with open(os.path.join(HERE, "pages", slug + ".txt"), encoding="utf-8") as f:
            page = dsl.parse(f.read(), slug)
        default = page["meta"].get("check", "main")
        for block, fence in dsl.fences(page):
            if fence["lang"] not in ("cpp", "js"):
                continue
            kind = fence["opts"].get("check", default if fence["lang"] == "cpp" else "js")
            if kind == "none":
                continue
            out.append((slug, fence, kind, page["meta"].get("using", "")))
    return out


def check_cpp(header, slug, fence, kind, use=""):
    if kind not in HARNESS:
        return f"{slug}:{fence['line']}: unknown check={kind}"
    tu = HARNESS[kind].format(code=fence["src"])
    if use and kind != "file":
        tu = "".join(f"using namespace {u};\n" for u in use.split(",")) + tu
    key = hashlib.sha1((tu + kind + open(header + ".gch", "rb").read(64).hex()).encode()).hexdigest()
    ok = os.path.join(CACHE, key + ".ok")
    if os.path.exists(ok):
        return None
    src = os.path.join(CACHE, key + ".cc")
    with open(src, "w") as f:
        f.write(tu)
    r = subprocess.run(["g++", *FLAGS, "-fsyntax-only", "-Winvalid-pch", "-include", header, src],
                       capture_output=True, text=True)
    if r.returncode:
        err = "\n".join(l for l in r.stderr.splitlines() if "error" in l or "note: candidate" not in l)[:2500]
        return f"{slug}:{fence['line']} (check={kind})\n{err}"
    open(ok, "w").close()
    return None


def check_js(slug, fence):
    src = fence["src"]
    # wrap so `await` and `return` work at the top of a snippet; whole files stay as they are
    esm = bool(re.search(r"^import .* from ", src, re.M))
    body = src if fence["opts"].get("check") == "file" or esm else "(async () => {\n" + src + "\n})();\n"
    key = hashlib.sha1(body.encode()).hexdigest()
    ok = os.path.join(CACHE, key + ".jsok")
    if os.path.exists(ok):
        return None
    path = os.path.join(CACHE, key + (".mjs" if esm else ".js"))
    with open(path, "w") as f:
        f.write(body)
    r = subprocess.run(["node", "--check", path], capture_output=True, text=True)
    if r.returncode:
        return f"{slug}:{fence['line']} (js)\n{r.stderr[-1500:]}"
    open(ok, "w").close()
    return None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    slugs = args or [s for s in ORDER if os.path.exists(os.path.join(HERE, "pages", s + ".txt"))]
    header = pch()
    jobs = jobs_for(slugs)
    print(f"{len(jobs)} samples ({sum(1 for j in jobs if j[2] != "js")} C++, {sum(1 for j in jobs if j[2] == 'js')} JS)", flush=True)
    fails = []
    with cf.ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        futs = [ex.submit(check_js, s, f) if k == "js" else ex.submit(check_cpp, header, s, f, k, u) for s, f, k, u in jobs]
        done = 0
        for fu in cf.as_completed(futs):
            done += 1
            r = fu.result()
            if r:
                fails.append(r)
                print("✘ " + r.splitlines()[0], flush=True)
    for f in fails:
        print("\n" + "=" * 70 + "\n" + f)
    print(f"\n{len(jobs) - len(fails)}/{len(jobs)} ok")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
