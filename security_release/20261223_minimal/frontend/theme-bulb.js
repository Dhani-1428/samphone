/**
 * Hanging pull-cord theme bulb for live samphone.eu.
 * Uses the same localStorage key + html.dark class as the storefront.
 * Does not replace the React UI — additive only.
 */
(function () {
  if (window.__samphoneThemeBulbMounted) return;
  window.__samphoneThemeBulbMounted = true;

  var KEY = "samphone-theme";
  var PULL_TRIGGER = 28;
  var PULL_MAX = 42;

  var COPY = {
    en: {
      dark: "Pull down to see dark mode",
      light: "Pull down for light mode",
      toDark: "Switch to dark mode",
      toLight: "Switch to light mode",
    },
    pt: {
      dark: "Puxe para ver o modo escuro",
      light: "Puxe para o modo claro",
      toDark: "Mudar para modo escuro",
      toLight: "Mudar para modo claro",
    },
  };

  function lang() {
    var htmlLang = (document.documentElement.lang || "en").toLowerCase();
    if (htmlLang.indexOf("pt") === 0) return "pt";
    try {
      var stored = localStorage.getItem("samphone-lang") || localStorage.getItem("i18nextLng") || "";
      if (String(stored).toLowerCase().indexOf("pt") === 0) return "pt";
    } catch (e) {}
    return htmlLang.indexOf("pt") === 0 ? "pt" : "en";
  }

  function currentTheme() {
    return document.documentElement.classList.contains("dark") ? "dark" : "light";
  }

  function applyTheme(next) {
    var dark = next === "dark";
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.style.colorScheme = next;
    try {
      localStorage.setItem(KEY, next);
    } catch (e) {}
    window.dispatchEvent(new CustomEvent("samphone-theme-change", { detail: next }));
    syncUi();
  }

  function toggleTheme() {
    applyTheme(currentTheme() === "dark" ? "light" : "dark");
  }

  window.__samphoneToggleTheme = toggleTheme;

  var root = document.createElement("div");
  root.id = "samphone-theme-bulb";
  root.innerHTML =
    '<p class="stb-hint" aria-hidden="true"></p>' +
    '<button type="button" class="stb-btn" data-testid="button-theme-toggle">' +
    '<span class="stb-mount" aria-hidden="true"></span>' +
    '<span class="stb-cord" aria-hidden="true"></span>' +
    '<span class="stb-bulb-wrap" aria-hidden="true">' +
    '<span class="stb-glow"></span>' +
    '<svg class="stb-svg" width="18" height="22" viewBox="0 0 18 22" fill="none">' +
    '<path d="M9 1.2c-3.2 0-5.8 2.5-5.8 5.6 0 2.1 1.1 3.9 2.7 5 .6.4.9 1 .9 1.7v1.1h4.4v-1.1c0-.7.3-1.3.9-1.7 1.6-1.1 2.7-2.9 2.7-5C14.8 3.7 12.2 1.2 9 1.2Z" fill="currentColor" stroke-width="0.8" class="stb-bulb-path"/>' +
    '<path class="stb-shine" d="M7.2 7.1c.5-1.1 1.4-1.7 1.8-1.7.4 0 1.3.6 1.8 1.7" stroke-width="0.9" stroke-linecap="round"/>' +
    '<rect x="6.2" y="14.4" width="5.6" height="1.5" rx="0.4" class="stb-base1"/>' +
    '<rect x="6.6" y="16.1" width="4.8" height="1.3" rx="0.4" class="stb-base2"/>' +
    '<rect x="7.1" y="17.6" width="3.8" height="1.6" rx="0.5" class="stb-base3"/>' +
    "</svg></span></button>";

  function mount() {
    if (!document.body) return;
    if (!document.getElementById("samphone-theme-bulb")) {
      document.body.appendChild(root);
    }
    syncUi();
  }

  var hintEl = root.querySelector(".stb-hint");
  var btn = root.querySelector(".stb-btn");
  var cord = root.querySelector(".stb-cord");
  var wrap = root.querySelector(".stb-bulb-wrap");
  var path = root.querySelector(".stb-bulb-path");
  var shine = root.querySelector(".stb-shine");
  var b1 = root.querySelector(".stb-base1");
  var b2 = root.querySelector(".stb-base2");
  var b3 = root.querySelector(".stb-base3");

  function syncUi() {
    var dark = currentTheme() === "dark";
    var c = COPY[lang()] || COPY.en;
    var hint = dark ? c.light : c.dark;
    hintEl.textContent = hint;
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
    btn.setAttribute("aria-label", dark ? c.toLight : c.toDark);
    btn.title = hint;
    path.setAttribute("stroke", dark ? "#5B6478" : "#E0A820");
    shine.setAttribute("stroke", dark ? "#C5D0E8" : "#FFF6D6");
    shine.setAttribute("opacity", dark ? "0.35" : "0.9");
    b1.setAttribute("fill", dark ? "#6B7280" : "#C4A035");
    b2.setAttribute("fill", dark ? "#5B6478" : "#A88628");
    b3.setAttribute("fill", dark ? "#4B5563" : "#8F7220");
    setPull(0);
  }

  function setPull(px) {
    var cordH = 10 + px * 0.55;
    cord.style.height = cordH + "px";
    wrap.style.top = 2 + cordH + "px";
  }

  var startY = null;
  var maxPull = 0;
  var handledByPull = false;
  var busy = false;

  function finishToggle() {
    if (busy) return;
    busy = true;
    toggleTheme();
    setPull(0);
    maxPull = 0;
    setTimeout(function () {
      busy = false;
    }, 380);
  }

  btn.addEventListener("pointerdown", function (e) {
    try {
      btn.setPointerCapture(e.pointerId);
    } catch (err) {}
    startY = e.clientY;
    maxPull = 0;
    handledByPull = false;
  });
  btn.addEventListener("pointermove", function (e) {
    if (startY == null) return;
    var dy = Math.max(0, Math.min(PULL_MAX, e.clientY - startY));
    maxPull = Math.max(maxPull, dy);
    setPull(dy);
  });
  function endPointer() {
    var should = maxPull >= PULL_TRIGGER;
    startY = null;
    if (should) {
      handledByPull = true;
      finishToggle();
    } else {
      setPull(0);
    }
  }
  btn.addEventListener("pointerup", endPointer);
  btn.addEventListener("pointercancel", function () {
    startY = null;
    maxPull = 0;
    setPull(0);
  });
  btn.addEventListener("click", function () {
    if (handledByPull) {
      handledByPull = false;
      return;
    }
    finishToggle();
  });

  window.addEventListener("samphone-theme-change", syncUi);
  // Language select changes html lang asynchronously.
  var obs = new MutationObserver(syncUi);
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["lang", "class"] });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mount);
  } else {
    mount();
  }
})();
