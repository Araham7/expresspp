"""Site configuration: languages, sidebar groups, page order."""

REPO = "https://github.com/Araham7"

# code, folder, hreflang, native name, direction, extra Google font for the script
LANGS = [
    ("en", "en", "en", "English", "ltr", None),
    ("hinglish", "hinglish", "hi-Latn", "Hinglish", "ltr", None),
    ("hi", "hi", "hi", "हिन्दी", "ltr", "Noto Sans Devanagari"),
    ("bn", "bn", "bn", "বাংলা", "ltr", "Noto Sans Bengali"),
    ("zh", "zh", "zh-Hans", "中文 (简体)", "ltr", "Noto Sans SC"),
    ("es", "es", "es", "Español", "ltr", None),
    ("ar", "ar", "ar", "العربية", "rtl", "IBM Plex Sans Arabic"),
    ("fr", "fr", "fr", "Français", "ltr", None),
    ("pt", "pt", "pt-BR", "Português", "ltr", None),
    ("ru", "ru", "ru", "Русский", "ltr", None),
    ("ja", "ja", "ja", "日本語", "ltr", "Noto Sans JP"),
    ("id", "id", "id", "Bahasa Indonesia", "ltr", None),
]

# sidebar groups (id -> UI string key), in order
GROUPS = [
    ("learn", "ui.g.learn"),
    ("tools", "ui.g.tools"),
    ("core", "ui.g.core"),
    ("middleware", "ui.g.middleware"),
    ("security", "ui.g.security"),
    ("nevla", "ui.g.nevla"),
    ("packages", "ui.g.packages"),
    ("more", "ui.g.more"),
]

# page order (prev / next follows this); each page file says its own group
ORDER = [
    "index", "getting-started", "cpp-for-js", "tutorial", "concepts", "project-structure", "testing",
    "deployment", "migrate",
    "cli", "nodemonpp",
    "app", "routing", "req", "res", "errors", "fast", "json",
    "body", "static", "logger", "cors", "helmet", "rate-limit", "cookie-parser", "upload", "validate", "views",
    "env", "jwt", "hash", "crypto", "offload",
    "nevla", "nevla-schema", "nevla-model", "nevla-query", "nevla-document", "nevla-aggregate", "nevla-typed",
    "nevla-advanced", "nevla-express",
    "axiospp", "nodemailerpp", "socketiopp", "bullmqpp", "telegram",
    "performance", "faq",
]
