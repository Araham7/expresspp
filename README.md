# Express++ docs 🌍 (branch `docs`)

Documentation website of the Express++ ecosystem, in **12 languages**, 49 chapters each (588 pages):

English · Hinglish · हिन्दी · বাংলা · 中文 · Español · العربية · Français · Português · Русский · 日本語 · Bahasa Indonesia

This branch holds only the docs. The library code is on the `main` branch.

Live (after GitHub Pages is switched on): **https://araham7.github.io/expresspp/**

## Switch on GitHub Pages (once)

1. GitHub → `Araham7/expresspp` → **Settings → Pages**
2. *Build and deployment* → **Source: Deploy from a branch** → Branch: **docs**, folder: **/docs** → Save
3. After 1-2 minutes the site is live at `https://araham7.github.io/expresspp/`

The root page sends each visitor to their browser's language (Hindi browser → `/hi/`, Bangla → `/bn/` ...). Every page has a language menu at the top, search (`/`), light/dark theme, Copy buttons on code and a mobile menu.

## Folders

```
docs branch
├── source/
│   ├── build.py        # builds the site (Python 3 only, no packages)
│   ├── dsl.py          # parser for the page source format
│   ├── siteconf.py     # languages, navigation, chapter order
│   ├── verify.py       # compiles / runs every code example against the real packages
│   ├── pages/          # 49 chapters (English text + C++ and Node.js examples)
│   ├── i18n/<lang>/    # translations, one JSON per chapter
│   └── assets/         # style.css, app.js (search, theme, copy, language menu)
├── docs/               # the BUILT site that GitHub Pages serves. Do not edit by hand.
└── PROGRESS.md         # translation log
```

## Changing something

```bash
cd source
python3 build.py --check          # rebuilds ../docs; fails if a translation is broken
python3 build.py --report         # translation coverage per language
python3 build.py --todo hi app    # untranslated strings of one chapter, as English JSON
git add -A && git commit -m "docs: ..." && git push origin docs
```

- **Text:** edit `source/pages/<chapter>.txt` (English) and the same key in `source/i18n/<lang>/<chapter>.json`. Spans in `` `backticks` `` and `(page:...)` links must stay identical in every language (`--check` verifies this).
- **Code examples** live once in `pages/*.txt` and are shared by all languages.
- **Another domain / repo name:** `SITE_URL=https://example.com python3 build.py` (sitemap, language links and 404 page use it).

**About the translations:** they were made by Claude (AI). A native speaker should read each language once, especially for technical terms.
