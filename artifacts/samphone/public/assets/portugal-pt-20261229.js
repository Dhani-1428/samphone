/* Show Portugal Portuguese on the frozen live storefront when the language is Portuguese. */
(function () {
  var EXACT = {
    CARDS: "CARTÕES",
    TOOLS: "FERRAMENTAS",
    Cards: "Cartões",
    Tools: "Ferramentas",
    SMARTPHONES: "TELEMÓVEIS",
    Smartphones: "Telemóveis",
    "Crazy Deals": "Ofertas especiais",
    "Service Pack": "Pacote de serviço",
    "Cut-Offs": "Hora-limite",
    "CUT-OFF :": "HORA-LIMITE :",
    Checkout: "Finalizar compra",
    "Checkout 100% seguro": "Pagamento 100% seguro",
    "Checkout 100% seguro e fiável": "Pagamento 100% seguro e fiável",
    "Checkout seguro": "Pagamento seguro",
    "Continuar para checkout": "Continuar para o pagamento",
    "Login para ver preço": "Inicie sessão para ver o preço",
    Onboarding: "Primeiros passos",
    "Voltar ao login": "Voltar ao início de sessão",
    "Acessórios Mobile": "Acessórios para telemóvel",
    "Revise os artigos e avance para o checkout": "Reveja os artigos e avance para o pagamento",
    "Preço com IVA incluído. Portes calculados no checkout.": "Preço com IVA incluído. Portes calculados no pagamento.",
    "Preços sem IVA para o país da sua conta (exceto telemóveis). Portes calculados no checkout.":
      "Preços sem IVA para o país da sua conta (exceto telemóveis). Portes calculados no pagamento.",
    "Impostos e portes calculados no checkout": "Impostos e portes calculados no pagamento",
    "Complete o seu perfil para um checkout mais rápido.": "Complete o seu perfil para um pagamento mais rápido.",
    "Número de tracking": "Número de seguimento",
    "Email usado no checkout": "Email usado no pagamento",
    "Previous slide": "Diapositivo anterior",
    "Next slide": "Diapositivo seguinte",
    New: "Novo",
    NEW: "NOVO",
    "Condição: New": "Condição: Novo",
    "In stock": "Em stock",
    Wishlist: "Favoritos",
    "Track Order": "Acompanhar encomenda",
    "Log In": "Iniciar sessão",
    Register: "Registo",
    Helpdesk: "Apoio ao cliente",
    "Serviço de cliente": "Apoio ao cliente",
    "O seu parceiro de confiança em acessórios móveis e gadgets.":
      "O seu parceiro de confiança em acessórios para telemóvel.",
    "Design cover": "Capa de design",
    "Tipo: Design cover": "Tipo: Capa de design",
  };

  var TITLE_WORDS = {
    COVER: "CAPA",
    COVERS: "CAPAS",
    CASE: "CAPA",
    CASES: "CAPAS",
    BROWN: "CASTANHO",
    ORANGE: "LARANJA",
    BLACK: "PRETO",
    BLUE: "AZUL",
    WHITE: "BRANCO",
    GRAY: "CINZENTO",
    GREY: "CINZENTO",
    GREEN: "VERDE",
    RED: "VERMELHO",
    GOLD: "DOURADO",
    PINK: "ROSA",
    PURPLE: "ROXO",
    YELLOW: "AMARELO",
    SILVER: "PRATA",
    LIGHT: "CLARO",
    DARK: "ESCURO",
    GLASS: "VIDRO",
    SCREEN: "ECRÃ",
    SCREENS: "ECRÃS",
    BATTERY: "BATERIA",
    CHARGER: "CARREGADOR",
    CABLE: "CABO",
    CABLES: "CABOS",
    NEW: "NOVO",
    COMPLETE: "COMPLETO",
    FULL: "COMPLETO",
    ACCESSORIES: "ACESSÓRIOS",
    SCREWDRIVER: "CHAVE DE FENDAS",
    WITH: "COM",
    VARIOUS: "VÁRIOS",
    "MULTI-PURPOSE": "MULTIUSOS",
  };

  var PHRASES = [
    [/\bprotecção\b/gi, "proteção"],
    [/\bprotecções\b/gi, "proteções"],
    [/\bexacto\b/gi, "exato"],
    [/\bexactos\b/gi, "exatos"],
    [/\bmodelo exacto\b/gi, "modelo exato"],
    [/\bfilmes de ecrã\b/gi, "películas de ecrã"],
    [/\bfilme de ecrã\b/gi, "película de ecrã"],
    [/\bcelulares\b/gi, "telemóveis"],
    [/\bcelular\b/gi, "telemóvel"],
    [/\btelas?\b/gi, "ecrã"],
    [/\bestoque\b/gi, "stock"],
    [/\bcontato\b/gi, "contacto"],
    [/\bCondição:\s*New\b/gi, "Condição: Novo"],
    [/\brevise os artigos\b/gi, "reveja os artigos"],
    [/\btracking DPD\b/gi, "seguimento DPD"],
    [/\bpower banks\b/gi, "baterias externas"],
    [/\bpower bank\b/gi, "bateria externa"],
  ];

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
    hi: "जस्ट लैंडेड — हमारे नए प्रोडक्ट देखें!",
    pa: "ਹੁਣੇ ਆਏ — ਨਵੇਂ ਉਤਪਾਦ ਵੇਖੋ!",
    ur: "ابھی آئے — نئی مصنوعات دیکھیں!",
  };
  var BADGE_RE = /^(new|news|novo|nouveau|nuevo|nieuw|न्यू|ਨਵਾਂ|نیا)$/i;
  var busy = false;

  function lang() {
    var stored = "";
    try {
      stored = localStorage.getItem("samphone-lang") || "";
    } catch (e) {}
    var html = (document.documentElement.lang || "").toLowerCase();
    var value = (stored || html || "pt").toLowerCase();
    return BADGE[value] ? value : "pt";
  }

  function rewritePhrases(text) {
    var out = text;
    for (var i = 0; i < PHRASES.length; i++) out = out.replace(PHRASES[i][0], PHRASES[i][1]);
    return out;
  }

  function rewriteTitle(text) {
    if (!text || text.length > 140) return text;
    if (!/\b(COVER|BROWN|ORANGE|BLACK|BLUE|WHITE|GRAY|GREY|GLASS|SCREEN|BATTERY|CHARGER|CABLE|SCREWDRIVER|ACCESSORIES)\b/.test(text)) {
      return text;
    }
    return text.replace(/\b[A-Z][A-Z-]*\b/g, function (token) {
      return TITLE_WORDS[token] || token;
    });
  }

  function rewriteText(text) {
    var trimmed = (text || "").trim();
    if (!trimmed) return text;
    var next = EXACT[trimmed] || trimmed;
    next = rewritePhrases(next);
    next = rewriteTitle(next);
    if (next === trimmed) return text;
    return text.replace(trimmed, next);
  }

  function walk(node) {
    if (!node) return;
    if (node.nodeType === 3) {
      var parent = node.parentElement;
      if (!parent) return;
      var tag = parent.tagName;
      if (tag === "SCRIPT" || tag === "STYLE" || tag === "TEXTAREA" || tag === "INPUT") return;
      var current = node.nodeValue || "";
      var rewritten = rewriteText(current);
      if (rewritten !== current) node.nodeValue = rewritten;
      return;
    }
    if (node.nodeType !== 1) return;
    var el = node;
    if (el.tagName === "SCRIPT" || el.tagName === "STYLE") return;
    var kids = el.childNodes;
    for (var i = 0; i < kids.length; i++) walk(kids[i]);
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

  function paintTitle() {
    if (lang() !== "pt") return;
    var title = document.title || "";
    var next = title
      .replace(/^Cart \|/, "Carrinho |")
      .replace(/^Login \|/, "Entrar |")
      .replace(/^Checkout \|/, "Finalizar compra |")
      .replace(/^New arrivals \|/, "Novidades |");
    next = rewriteTitle(rewritePhrases(next));
    if (next !== title) document.title = next;
  }

  function apply() {
    if (busy) return;
    busy = true;
    try {
      paintBadges();
      paintNewPageTitle();
      if (lang() === "pt") {
        walk(document.body);
        paintTitle();
      }
    } finally {
      busy = false;
    }
  }

  apply();
  var obs = new MutationObserver(function () {
    apply();
  });
  obs.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  window.addEventListener("storage", apply);
  document.addEventListener("change", function (ev) {
    if (ev.target && ev.target.tagName === "SELECT") setTimeout(apply, 0);
  });
})();
