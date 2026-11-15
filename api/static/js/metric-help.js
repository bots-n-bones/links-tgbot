(function () {
  "use strict";
  var active = null, pinned = false, timer;
  function position() {
    if (!active) return;
    var button = active.querySelector('button'), popup = active.querySelector('[role="tooltip"]');
    var rect = button.getBoundingClientRect(), gap = 8, edge = 12;
    var width = document.documentElement.clientWidth, height = window.innerHeight;
    popup.style.left = Math.max(edge, Math.min(rect.left, width - popup.offsetWidth - edge)) + 'px';
    if (width <= 520) {
      popup.style.top = edge + 'px';
      popup.style.maxHeight = Math.max(0, height - edge * 2) + 'px';
      return;
    }
    var below = height - rect.bottom - gap - edge, above = rect.top - gap - edge;
    var useBelow = below >= popup.scrollHeight || below >= above;
    popup.style.maxHeight = Math.max(0, useBelow ? below : above) + 'px';
    popup.style.top = (useBelow ? rect.bottom + gap : Math.max(edge, rect.top - gap - popup.offsetHeight)) + 'px';
  }
  function close() {
    clearTimeout(timer);
    if (!active) return;
    active.querySelector('[role="tooltip"]').hidden = true;
    active.querySelector('button').setAttribute('aria-expanded', 'false');
    active = null; pinned = false;
  }
  function open(wrapper) {
    clearTimeout(timer);
    if (active !== wrapper) { close(); active = wrapper; }
    wrapper.querySelector('[role="tooltip"]').hidden = false;
    wrapper.querySelector('button').setAttribute('aria-expanded', 'true');
    position();
  }
  function deferClose(wrapper) {
    if (!pinned) timer = setTimeout(function () {
      if (active === wrapper && !wrapper.contains(document.activeElement)) close();
    }, 180);
  }
  document.querySelectorAll('.metric-help').forEach(function (wrapper) {
    var button = wrapper.querySelector('button');
    wrapper.querySelector('.metric-help-close')?.addEventListener('click', close);
    wrapper.addEventListener('pointerenter', function (event) { if (event.pointerType !== 'touch') open(wrapper); });
    wrapper.addEventListener('pointerleave', function () { deferClose(wrapper); });
    button.addEventListener('focus', function () { open(wrapper); });
    wrapper.addEventListener('focusout', function (event) { if (!wrapper.contains(event.relatedTarget)) close(); });
    button.addEventListener('click', function () {
      if (active === wrapper && pinned) close();
      else { open(wrapper); pinned = true; }
    });
  });
  document.addEventListener('pointerdown', function (event) { if (active && !active.contains(event.target)) close(); });
  document.addEventListener('keydown', function (event) { if (event.key === 'Escape') close(); });
  window.addEventListener('resize', position);
  window.addEventListener('scroll', function (event) {
    if (active && !active.querySelector('[role="tooltip"]').contains(event.target)) close();
  }, true);
})();
