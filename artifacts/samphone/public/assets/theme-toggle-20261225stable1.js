/* Compact sun/moon theme toggle + stale catalog cache sweep */
(function () {
  try {
    function sweep(store) {
      var keys = [];
      for (var i = 0; i < store.length; i++) {
        var k = store.key(i);
        if (k) keys.push(k);
      }
      for (var j = 0; j < keys.length; j++) {
        var key = keys[j];
        if (
          key.indexOf("samphone-products-cache") === 0 ||
          key.indexOf("samphone-model-catalog") === 0 ||
          key.indexOf("samphone-woo-categories") === 0
        ) {
          if (key.indexOf("v15-lens-parts") === -1 && key.indexOf("v9-lens") === -1) {
            store.removeItem(key);
          }
        }
      }
    }
    /* sweep(localStorage); */
    /* sweep(sessionStorage); */
  } catch (e) {}
})();

(function () {
  if (window.__samphoneThemeBulbMounted) return;
  window.__samphoneThemeBulbMounted = true;

  var KEY = "samphone-theme";
  var COPY = {
    en: { toDark: "Switch to dark mode", toLight: "Switch to light mode" },
    pt: { toDark: "Mudar para modo escuro", toLight: "Mudar para modo claro" },
  };

  function lang() {
    var htmlLang = (document.documentElement.lang || "en").toLowerCase();
    if (htmlLang.indexOf("pt") === 0) return "pt";
    try {
      var stored = localStorage.getItem("samphone-lang") || localStorage.getItem("i18nextLng") || "";
      if (String(stored).toLowerCase().indexOf("pt") === 0) return "pt";
    } catch (e) {}
    return "en";
  }

  function currentTheme() {
    return document.documentElement.classList.contains("dark") ? "dark" : "light";
  }

  function applyTheme(next) {
    var dark = next === "dark";
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.style.colorScheme = next;
    try { localStorage.setItem(KEY, next); } catch (e) {}
    window.dispatchEvent(new CustomEvent("samphone-theme-change", { detail: next }));
    syncUi();
  }

  function toggleTheme() {
    applyTheme(currentTheme() === "dark" ? "light" : "dark");
  }
  window.__samphoneToggleTheme = toggleTheme;

  var SUN =
    '<svg class="stb-icon stb-sun" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<circle cx="12" cy="12" r="4"></circle>' +
    '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path>' +
    "</svg>";
  var MOON =
    '<svg class="stb-icon stb-moon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>' +
    "</svg>";

  // Remove any leftover pull-cord markup from older overlays
  try {
    var old = document.getElementById("samphone-theme-bulb");
    if (old && old.parentNode) old.parentNode.removeChild(old);
  } catch (e) {}

  var root = document.createElement("div");
  root.id = "samphone-theme-bulb";
  root.innerHTML = '<button type="button" class="stb-btn" data-testid="button-theme-toggle">' + SUN + MOON + "</button>";
  var btn = root.querySelector(".stb-btn");

  function syncUi() {
    var dark = currentTheme() === "dark";
    var copy = COPY[lang()] || COPY.en;
    var label = dark ? copy.toLight : copy.toDark;
    root.classList.toggle("is-dark", dark);
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
  }

  btn.addEventListener("click", function (e) {
    e.preventDefault();
    toggleTheme();
  });
  window.addEventListener("samphone-theme-change", syncUi);

  function mount() {
    if (!document.body) return;
    var existing = document.getElementById("samphone-theme-bulb");
    if (existing && existing !== root) {
      try { existing.parentNode.removeChild(existing); } catch (e) {}
    }
    if (!document.getElementById("samphone-theme-bulb")) {
      document.body.appendChild(root);
    }
    syncUi();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mount);
  } else {
    mount();
  }
})();
