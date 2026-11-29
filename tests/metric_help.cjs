// Interaction checks without a browser or network.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
function emitter(extra = {}) {
  const listeners = {};
  return Object.assign({
    addEventListener(type, handler) { (listeners[type] ||= []).push(handler); },
    fire(type, event = {}) { (listeners[type] || []).forEach(fn => fn(event)); }
  }, extra);
}
const button = emitter({
  attrs: {}, setAttribute(key, value) { this.attrs[key] = value; },
  getBoundingClientRect() { return {left: 350, top: 500, bottom: 536}; }
});
const popup = {hidden: true, style: {}, offsetWidth: 366, offsetHeight: 300, scrollHeight: 300,
  contains(target) { return target === this; }};
const closeButton = emitter();
const wrapper = emitter({
  querySelector(selector) { return selector === 'button' ? button : selector === '.metric-help-close' ? closeButton : popup; },
  contains(target) { return [this, button, popup].includes(target); }
});
const document = emitter({activeElement: null, documentElement: {clientWidth: 390},
  querySelectorAll() { return [wrapper]; }});
const window = emitter({innerHeight: 700});
let scheduled;
vm.runInNewContext(fs.readFileSync('api/static/js/metric-help.js', 'utf8'), {
  document, window,
  setTimeout(fn) { scheduled = fn; return 1; }, clearTimeout() { scheduled = null; }
});
wrapper.fire('pointerenter', {pointerType: 'mouse'});
assert.equal(popup.hidden, false);
assert.equal(button.attrs['aria-expanded'], 'true');
assert.equal(popup.style.left, '12px'); // Does not overflow a mobile-width viewport.
assert.ok(parseFloat(popup.style.top) >= 12);
assert.ok(parseFloat(popup.style.top) + popup.offsetHeight < 700);
wrapper.fire('pointerleave'); scheduled();
assert.equal(popup.hidden, true);
wrapper.fire('pointerenter', {pointerType: 'touch'});
assert.equal(popup.hidden, true); // Touch uses click, not emulated hover.
button.fire('click');
assert.equal(popup.hidden, false);
wrapper.fire('pointerleave');
assert.equal(scheduled, null); // A tapped/pinned popup remains readable.
document.fire('keydown', {key: 'Escape'});
assert.equal(popup.hidden, true);
button.fire('focus');
assert.equal(popup.hidden, false);
wrapper.fire('focusout', {relatedTarget: {}});
assert.equal(popup.hidden, true);
button.fire('click');
document.fire('pointerdown', {target: {}});
assert.equal(popup.hidden, true);
button.fire('click'); window.fire('scroll', {target: popup});
assert.equal(popup.hidden, false); // Scrolling help itself does not dismiss it.
window.fire('scroll', {target: document});
assert.equal(popup.hidden, true);
button.fire('click'); closeButton.fire('click');
assert.equal(popup.hidden, true);
console.log('Metric help: hover, touch, focus, Escape, outside dismissal and viewport placement pass.');
