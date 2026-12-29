/* Localize the hardcoded live New badge and restore the New Arrivals page title. */
(function () {
  var BADGE = {
    pt: "Novo",
    en: "New",
    fr: "Nouveau",
    es: "Nuevo",
    nl: "Nieuw",
    hi: "न्यू",
    pa: "ਨਵਾਂ",
    ur: "نیا",
  };
  var TITLE = {
    pt: "Novidades",
    en: "New Arrivals",
    fr: "Nouveautés",
    es: "Nuevas llegadas",
    nl: "Nieuwkomers",
    hi: "न्यू अराइवल्स",
    pa: "ਨਵੇਂ ਆਗਮਨ",
    ur: "نئے آنے والے",
  };
  var SUB = {
    pt: "Acabaram de chegar — veja as últimas adições!",
    en: "Just landed — check out our latest additions!",
    fr: "Je viens d'atterrir : découvrez nos derniers ajouts !",
    es: "Acabo de aterrizar: ¡mira nuestras últimas incorporaciones!",
    nl: "Net geland - bekijk onze nieuwste toevoegingen!",
    hi: "जस्ट लैंडेड — हमारे लेटेस्ट एडिशन चेक आउट करें!",
    pa: "ਹੁਣੇ ਹੀ ਉਤਰਿਆ — ਸਾਡੇ ਨਵੀਨਤਮ ਜੋੜਾਂ ਦੀ ਜਾਂਚ ਕਰੋ!",
    ur: "ابھی اترا ہے — ہمارے تازہ ترین اضافے چیک کریں!",
  };
  var BADGE_RE = /^(new|news|novo|nouveau|nuevo|nieuw|न्यू|ਨਵਾਂ|نیا)$/i;

  function lang() {
    var stored = "";
    try {
      stored = localStorage.getItem("samphone-lang") || "";
    } catch (e) {}
    var html = (document.documentElement.lang || "").toLowerCase();
    var value = (stored || html || "pt").toLowerCase();
    return BADGE[value] ? value : "pt";
  }

  function paintBadges() {
    var label = BADGE[lang()] || BADGE.pt;
    var nodes = document.querySelectorAll(".product-card span");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.className || String(el.className).indexOf("bg-brand") === -1) continue;
      var text = (el.textContent || "").trim();
      if (!BADGE_RE.test(text)) continue;
      if (el.textContent !== label) el.textContent = label;
    }
  }

  function paintNewPageTitle() {
    if (!/^\/new\/?$/.test(location.pathname)) return;
    if (document.getElementById("samphone-new-arrivals-title")) return;
    var grid = document.querySelector(".catalog-product-grid");
    if (!grid || !grid.parentElement) return;
    var wrap = document.createElement("div");
    wrap.id = "samphone-new-arrivals-title";
    wrap.style.margin = "0 0 1.25rem";
    var h1 = document.createElement("h1");
    h1.textContent = TITLE[lang()] || TITLE.pt;
    h1.style.cssText =
      "margin:0;font-size:1.65rem;font-weight:800;letter-spacing:-0.02em;color:#243F9F;";
    var bar = document.createElement("span");
    bar.style.cssText =
      "display:block;margin-top:0.5rem;height:4px;width:3rem;border-radius:999px;background:#F08A1A;";
    var p = document.createElement("p");
    p.textContent = SUB[lang()] || SUB.pt;
    p.style.cssText = "margin:0.5rem 0 0;font-size:0.875rem;color:#6B7280;";
    wrap.appendChild(h1);
    wrap.appendChild(bar);
    wrap.appendChild(p);
    grid.parentElement.insertBefore(wrap, grid);
  }

  function apply() {
    paintBadges();
    paintNewPageTitle();
  }

  apply();
  var obs = new MutationObserver(apply);
  obs.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  window.addEventListener("storage", apply);
  document.addEventListener("change", function (ev) {
    if (ev.target && ev.target.tagName === "SELECT") setTimeout(apply, 0);
  });
})();
