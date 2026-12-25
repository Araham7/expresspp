# Docs v2 progress (for resuming work)

Goal (user, 2026-11-19): fully detailed docs, EVERY function of every package with a C++ example and the
Node.js/Express equivalent side by side, beginner -> pro, in all 12 languages.

- Generator: source/build.py (+ dsl.py page format, siteconf.py order). `python3 source/build.py --only en`
- Verify: `python3 source/verify.py [slugs]` (g++ -fsyntax-only with PCH; node --check)
- Translations: `python3 source/build.py --report -v`, `--todo <lang> <slug>` -> write source/i18n/<lang>/<slug>.json
- h2 ids are prefixed `s-` so they never clash with api ids.
- UI strings: source/i18n/<lang>/_ui.json (new keys added in en: ui.g.*, ui.start, ui.newToCpp, ui.note/tip/warn, ui.partial, ui.l.*)

## English pages written
req

## Translation done (lang: pages)
(none)
EN pages done & verified: req res app routing errors fast json body static logger cors helmet rate-limit cookie-parser upload validate views env jwt hash crypto offload
- nevla: fixed setDebug(lambda) ambiguity (uncommitted in nevla_src; release as 0.5.1 + CHANGELOG at the end)
- expresspp: express::nv::errors maps QueryParamError/FormulaError -> 400 (uncommitted; release 0.5.1)
- nevla: fixed static-init crash for global `Model X = model(...)` (gModelsRef()) -> tests pass, installed. Release 0.5.1.
- EN pages done (31): + nevla nevla-schema nevla-model nevla-query nevla-document nevla-aggregate nevla-typed nevla-advanced nevla-express
- Sent user a PDF draft of 31 EN pages (expresspp-docs-draft-en.pdf). print CSS added.
- Remaining EN: index getting-started cpp-for-js tutorial concepts(project anchors s-async s-threads) project-structure testing deployment migrate cli nodemonpp axiospp nodemailerpp socketiopp bullmqpp telegram performance faq
- EN done: axiospp nodemailerpp socketiopp bullmqpp telegram (36 pages)
- EN done: cli nodemonpp (38)
- EN done: project-structure testing deployment concepts (42)
- EN done: cpp-for-js getting-started tutorial (tutorial app run end-to-end OK) (45)
- ALL 49 EN pages written, verified, links OK. Next: translations.
- hinglish done: index getting-started cpp-for-js tutorial concepts project-structure testing deployment migrate cli nodemonpp app routing req

## 2026-11-19 Hinglish 100% (1643/1643). Next: hi, then bn zh es ar fr pt ru ja id. Workflow: python3 build.py --todo <lang> <slug> -> write i18n/<lang>/<slug>.json -> build --only <lang>
- hi: done index..body (19 pages)
- 2026-11-19 hi 100%. Next: bn
- 2026-11-19 bn 100%. Next: zh es ar fr pt ru ja id
- 2026-11-19 zh 100%. Next: es ar fr pt ru ja id
- es: index..body done
- 2026-11-22 es 100%. Next: ar fr pt ru ja id (no PDFs per user)
- 2026-11-22: Arabic translation complete (49 chapters, RTL checked; fixed ++ direction in RTL text and TOC)
- 2026-11-22: French translation complete (49 chapters)
- 2026-11-22: Portuguese translation complete (49 chapters)
- 2026-11-22: Russian translation complete (49 chapters)
- ja: complete (49/49 pages), build check pass
- id: complete (49/49 pages), build check pass — sab 12 languages 100%
- 2026-12-25: offload page: Express++ 0.6.0 named worker pools (s-pools: pool, offloadPool, setThreads, stats, env table, tips), 19 new strings in all 11 languages; verify 888/888 ok
