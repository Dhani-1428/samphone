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
    "Decrease quantity": "Diminuir quantidade",
    "Increase quantity": "Aumentar quantidade",
    Quantity: "Quantidade",
    "Switch to dark mode": "Mudar para modo escuro",
    "Switch to light mode": "Mudar para modo claro",
    "Show password": "Mostrar palavra-passe",
    "Hide password": "Ocultar palavra-passe",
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
    FOR: "PARA",
    SIM: "SIM",
    CARD: "CARTÃO",
    CARDS: "CARTÕES",
    CALLS: "CHAMADAS",
    INTERNATIONAL: "INTERNACIONAIS",
    BALANCE: "SALDO",
    BONUS: "BÓNUS",
    "TOP-UPS": "CARREGAMENTOS",
    LANYARD: "CORDÃO",
    MONTH: "MÊS",
    MONTHS: "MESES",
    DAYS: "DIAS",
    DAY: "DIA",
    AND: "E",
    ONE: "UM",
    OTHER: "OUTRAS",
    NETWORKS: "REDES",
    RECHARGE: "RECARGA",
    MEMORY: "MEMÓRIA",
    ADAPTER: "ADAPTADOR",
    ADAPTORS: "ADAPTADORES",
    TRANSPARENT: "TRANSPARENTE",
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
  var origText = new WeakMap();
  var origAria = new WeakMap();
  var rewrittenText = new WeakMap();
  var rewrittenAria = new WeakMap();
  var titleOrig = "";
  var titleRewritten = "";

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
    if (!text || text.length > 180) return text;
    if (!/\b(COVER|BROWN|ORANGE|BLACK|BLUE|WHITE|GRAY|GREY|GLASS|SCREEN|BATTERY|CHARGER|CABLE|SCREWDRIVER|ACCESSORIES|WITH|CARD|CALLS|BALANCE|LANYARD|MONTH|MONTHS|DAYS?|FOR|AND|ONE|OTHER|NETWORKS|RECHARGE|MEMORY|ADAPTER|TRANSPARENT|capa|preto|branco|USB TO|TO C|C TO|TO IP|TO TYPE|TO MICRO|TYPE-C TO|USB-A TO|MALE TO|A TO L)\b/i.test(text)) {
      return text;
    }
    var next = text.replace(/\b[A-Za-z][A-Za-z-]*\b/g, function (token) {
      var mapped = TITLE_WORDS[token.toUpperCase()];
      if (!mapped) return token;
      if (token === token.toUpperCase()) return mapped;
      if (token[0] === token[0].toUpperCase()) return mapped.charAt(0) + mapped.slice(1).toLowerCase();
      return mapped.toLowerCase();
    });
    next = next
      .replace(/\bcapa preto\b/gi, "capa preta")
      .replace(/\bcapa branco\b/gi, "capa branca")
      .replace(/\bcapa castanho\b/gi, "capa castanha")
      .replace(/\bcapa cinzento\b/gi, "capa cinzenta")
      .replace(/\bcapa vermelho\b/gi, "capa vermelha")
      .replace(/\bcapa roxo\b/gi, "capa roxa")
      .replace(/\bcapa amarelo\b/gi, "capa amarela")
      .replace(/\bcapa dourado\b/gi, "capa dourada")
      .replace(/\bcartão sim\b/gi, "cartão SIM")
      .replace(/\bsim cartão\b/gi, "cartão SIM")
      .replace(/\bFOR(\d)/gi, "PARA $1")
      .replace(/\bDATA\b/g, "DADOS")
      .replace(/\bUSB TO\b/gi, "USB PARA")
      .replace(/\bTYPE-C TO\b/gi, "TYPE-C PARA")
      .replace(/\bUSB-A TO\b/gi, "USB-A PARA")
      .replace(/\bMALE TO\b/gi, "MACHO PARA")
      .replace(/\bFEMALE\b/gi, "FÊMEA")
      .replace(/\bA TO L\b/gi, "A PARA L")
      .replace(/\bC TO C\b/gi, "C PARA C")
      .replace(/\bC TO IP\b/gi, "C PARA IP")
      .replace(/\bTO TYPE-C\b/gi, "PARA TYPE-C")
      .replace(/\bTO TYPE C\b/gi, "PARA TYPE C")
      .replace(/\bTO MICRO\b/gi, "PARA MICRO")
      .replace(/\bTO IP\b/gi, "PARA IP")
      .replace(/\bTO USB-C\b/gi, "PARA USB-C")
      .replace(/\bTO C\b/gi, "PARA C")
      .replace(/\bdia to\b/gi, "dia para")
      .replace(/\bother networks\b/gi, "outras redes")
      .replace(/\bOUTRAS REDES\b/g, "outras redes")
      .replace(/\bpara um mês\b/gi, "para um mês");
    return next;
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
      if (rewritten !== current) {
        if (!origText.has(node)) origText.set(node, current);
        rewrittenText.set(node, rewritten);
        node.nodeValue = rewritten;
      }
      return;
    }
    if (node.nodeType !== 1) return;
    var el = node;
    if (el.tagName === "SCRIPT" || el.tagName === "STYLE") return;
    if (el.hasAttribute && el.hasAttribute("aria-label")) {
      var aria = el.getAttribute("aria-label") || "";
      var ariaNext = rewriteText(aria);
      if (ariaNext !== aria) {
        if (!origAria.has(el)) origAria.set(el, aria);
        rewrittenAria.set(el, ariaNext);
        el.setAttribute("aria-label", ariaNext);
      }
    }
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
    var existing = document.getElementById("samphone-new-arrivals-title");
    if (existing) {
      var heading = existing.querySelector("h1");
      var subtitle = existing.querySelector("p");
      var nextTitle = TITLE[lang()] || TITLE.pt;
      var nextSub = SUB[lang()] || SUB.pt;
      if (heading && heading.textContent !== nextTitle) heading.textContent = nextTitle;
      if (subtitle && subtitle.textContent !== nextSub) subtitle.textContent = nextSub;
      return;
    }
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
    if (/SAMPHONE — Smartphones and accessories in Lisbon/i.test(next)) {
      next = "SAMPHONE — Telemóveis e acessórios em Lisboa";
    }
    next = rewriteTitle(rewritePhrases(next));
    if (next !== title) {
      if (!titleOrig) titleOrig = title;
      titleRewritten = next;
      document.title = next;
    }
  }

  function restoreNode(node) {
    if (!node) return;
    if (node.nodeType === 3) {
      var rewritten = rewrittenText.get(node);
      if (rewritten && node.nodeValue === rewritten && origText.has(node)) {
        node.nodeValue = origText.get(node);
      }
      return;
    }
    if (node.nodeType !== 1) return;
    if (node.hasAttribute && node.hasAttribute("aria-label") && rewrittenAria.has(node)) {
      var ariaNow = node.getAttribute("aria-label") || "";
      if (ariaNow === rewrittenAria.get(node) && origAria.has(node)) {
        node.setAttribute("aria-label", origAria.get(node));
      }
    }
    var kids = node.childNodes;
    for (var i = 0; i < kids.length; i++) restoreNode(kids[i]);
  }

  function restorePortuguese() {
    restoreNode(document.body);
    if (titleRewritten && document.title === titleRewritten && titleOrig) {
      document.title = titleOrig;
    }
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
      } else {
        restorePortuguese();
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
