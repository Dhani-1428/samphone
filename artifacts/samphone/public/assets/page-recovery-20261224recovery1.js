(function () {
  /* Disabled: auto-reload recovery caused continuous blinking for shoppers. */
  if (window.__samphoneSilentCrashGuard) return;
  window.__samphoneSilentCrashGuard = true;
  try {
    sessionStorage.removeItem("samphone-silent-reload");
    sessionStorage.removeItem("samphone-reload-once");
    sessionStorage.removeItem("samphone-chunk-reload");
    sessionStorage.removeItem("samphone-recovery-fired");
  } catch (e) {}
})();
