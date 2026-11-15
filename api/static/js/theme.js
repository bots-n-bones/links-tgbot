/* Theme names and default match the supplied Bots and Bones guide. */
(function () {
  'use strict';
  function apply(theme, save) {
    theme = theme === 'night' ? 'night' : 'light';
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme === 'night' ? 'dark' : 'light';
    if (save) { try { localStorage.setItem('bnb-theme', theme); } catch (_) {} }
    document.querySelectorAll('[data-set-theme]').forEach(function (button) {
      button.setAttribute('aria-pressed', String(button.dataset.setTheme === theme));
    });
    document.dispatchEvent(new CustomEvent('bnb:theme', {detail: {theme: theme}}));
  }
  var stored;
  try { stored = localStorage.getItem('bnb-theme'); } catch (_) {}
  apply(stored, false);
  document.addEventListener('DOMContentLoaded', function () {
    apply(document.documentElement.dataset.theme, false);
    document.querySelectorAll('[data-set-theme]').forEach(function (button) {
      button.addEventListener('click', function () { apply(button.dataset.setTheme, true); });
    });
  });
  window.addEventListener('storage', function (event) {
    if (event.key === 'bnb-theme') apply(event.newValue, false);
  });
})();
