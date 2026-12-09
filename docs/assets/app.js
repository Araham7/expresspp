// Express++ docs: theme switch, language switch, copy buttons, mobile menu, search. Works without it too.
(function () {
  var script = document.currentScript;
  var root = document.documentElement;
  function store(key, value) {
    try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch (e) { return null; }
  }

  // theme: system -> dark/light toggle, remembered
  var themeBtn = document.getElementById("theme");
  if (themeBtn) themeBtn.addEventListener("click", function () {
    var now = root.getAttribute("data-theme") ||
      (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    var next = now === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    store("xpp-theme", next);
  });

  // language: same page in the other language, remembered for the root picker
  var lang = document.getElementById("lang");
  store("xpp-lang", location.pathname.split("/").slice(-2, -1)[0] || "en");
  if (lang) lang.addEventListener("change", function () {
    var target = lang.value + location.hash;
    store("xpp-lang", lang.value.split("/")[1]);
    location.href = target;
  });

  // mobile menu
  var menu = document.querySelector(".menu-btn");
  var sidebar = document.getElementById("sidebar");
  if (menu && sidebar) menu.addEventListener("click", function () {
    var open = sidebar.classList.toggle("open");
    menu.setAttribute("aria-expanded", open ? "true" : "false");
  });

  // copy buttons on code blocks
  var copyText = (script && script.dataset.copy) || "Copy";
  var copiedText = (script && script.dataset.copied) || "Copied";
  document.querySelectorAll(".code").forEach(function (fig) {
    var head = fig.querySelector(".code-head");
    var code = fig.querySelector("code");
    if (!head || !code) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "copy";
    b.textContent = copyText;
    b.addEventListener("click", function () {
      var text = code.innerText;
      var done = function () { b.textContent = copiedText; setTimeout(function () { b.textContent = copyText; }, 1500); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () {});
    });
    head.appendChild(b);
  });

  // search: loads ./search.json on first use
  var q = document.getElementById("q");
  var box = document.getElementById("results");
  var index = null, loading = false, active = -1;
  function load(cb) {
    if (index) return cb();
    if (loading) return;
    loading = true;
    fetch("search.json").then(function (r) { return r.json(); }).then(function (d) { index = d; cb(); })
      .catch(function () { index = []; cb(); });
  }
  function norm(s) { return (s || "").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, ""); }
  function render() {
    var term = norm(q.value.trim());
    box.innerHTML = "";
    active = -1;
    if (!term) { box.hidden = true; return; }
    var words = term.split(/\s+/);
    var hits = [];
    (index || []).forEach(function (e) {
      var hay = norm(e.t + " " + e.h + " " + e.x);
      var score = 0;
      for (var i = 0; i < words.length; i++) {
        if (hay.indexOf(words[i]) < 0) return;
        if (norm(e.h).indexOf(words[i]) >= 0) score += 3;
        if (norm(e.t).indexOf(words[i]) >= 0) score += 2;
        score += 1;
      }
      hits.push([score, e]);
    });
    hits.sort(function (a, b) { return b[0] - a[0]; });
    var seen = {};
    hits = hits.filter(function (h) { if (seen[h[1].u]) return false; seen[h[1].u] = 1; return true; }).slice(0, 8);
    if (!hits.length) {
      var li = document.createElement("li");
      li.className = "empty";
      li.textContent = q.dataset.empty || "Nothing found";
      box.appendChild(li);
    }
    hits.forEach(function (h) {
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = h[1].u;
      a.textContent = h[1].h;
      var small = document.createElement("small");
      small.textContent = h[1].t;
      a.appendChild(small);
      li.appendChild(a);
      box.appendChild(li);
    });
    box.hidden = false;
  }
  if (q && box) {
    q.addEventListener("focus", function () { load(function () {}); });
    q.addEventListener("input", function () { load(render); });
    q.addEventListener("keydown", function (ev) {
      var links = box.querySelectorAll("a");
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!links.length) return;
        active = (active + (ev.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
        links.forEach(function (l, i) { l.classList.toggle("on", i === active); });
      } else if (ev.key === "Enter" && links.length) {
        location.href = links[Math.max(active, 0)].getAttribute("href");
      } else if (ev.key === "Escape") {
        box.hidden = true; q.blur();
      }
    });
    document.addEventListener("click", function (ev) { if (!ev.target.closest(".search")) box.hidden = true; });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "/" && document.activeElement !== q && !/input|select|textarea/i.test(document.activeElement.tagName)) {
        ev.preventDefault(); q.focus();
      }
    });
  }
})();
