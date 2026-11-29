// Run with: node tests/telegram_login_sdk.cjs
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
let popupUrl;
const popup = {closed: false, focus() {}};
const handlers = {};
const browser = {
  addEventListener(event, handler) {handlers[event] = handler;},
  removeEventListener(event) {delete handlers[event];},
  open(url) {popupUrl = url; return popup;},
};
const document = {
  currentScript: null, readyState: 'complete',
  head: {appendChild() {}},
  createElement() {return {appendChild() {}};},
  createTextNode() {return {};}, querySelectorAll() {return [];},
  addEventListener() {},
};
const context = {
  window: browser, document,
  location: {origin: 'https://bnb-links.srv1681126.hstgr.cloud', pathname: '/login'},
  screen: {width: 1200, height: 900, availLeft: 0, availTop: 0},
  setTimeout() {}, URL, console,
};
vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, '../api/static/vendor/telegram-login.js'), 'utf8'),
  context,
);
let callbacks = 0;
let lastResult;
browser.Telegram.Login.init({client_id: 1234, scope: ['profile'], nonce: 'browser-nonce'});
browser.Telegram.Login.open(result => {callbacks += 1; lastResult = result;});
const url = new URL(popupUrl);
assert.equal(url.origin, 'https://oauth.telegram.org');
assert.equal(url.searchParams.get('origin'), context.location.origin);
assert.equal(url.searchParams.get('redirect_uri'), context.location.origin + '/login');
assert.equal(url.searchParams.get('nonce'), 'browser-nonce');
assert.equal(url.searchParams.get('scope'), 'openid profile');
handlers.message({origin: 'https://attacker.invalid', source: popup, data: {event: 'auth_result'}});
handlers.message({origin: url.origin, source: {}, data: {event: 'auth_result'}});
assert.equal(callbacks, 0, 'Untrusted message origins and senders must be rejected');
console.log('Telegram SDK: popup origin, redirect, nonce, scopes, message origin/source passed.');

const signedProfile = {id: 123, first_name: 'Test', auth_date: 1234, hash: 'signed-by-telegram'};
handlers.message({origin: url.origin, source: popup, data: {event: 'auth_result', result: signedProfile}});
assert.equal(callbacks, 1);
assert.equal(lastResult.legacy_auth.id, 123);
assert.equal(lastResult.legacy_auth.hash, 'signed-by-telegram');
console.log('Signed-profile postMessage is forwarded for server verification.');

// Reproduce confirmation window closing without a postMessage (the reported failure).
const timers = [];
context.setTimeout = cb => { timers.push(cb); };
context.fetch = async () => ({json: async () => ({origin: context.location.origin, user: signedProfile})});
browser.Telegram.Login.open(result => {lastResult = result;});
lastResult = null;
popup.closed = true;
assert.ok(timers.length);
timers.pop()();
setImmediate(() => {
  assert.equal(lastResult.legacy_auth.id, 123);
  console.log('Popup close fallback retrieves the signed Telegram profile.');
});

// Telegram embedded-browser flow must carry the same redirect URI.
setImmediate(async () => {
  const requests = [];
  context.fetch = async target => { requests.push(target); return {json: async () => ({url: 'https://oauth.telegram.org/test'})}; };
  browser.TelegramWebviewProxy = {postEvent() {}};
  context.TelegramWebviewProxy = browser.TelegramWebviewProxy;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../api/static/vendor/telegram-login.js'), 'utf8'), context);
  browser.Telegram.Login.init({client_id:1234, scope:['profile'], nonce:'browser-nonce'});
  browser.Telegram.WebView.receiveEvent('oauth_supported', {});
  await browser.Telegram.Login.open(() => {});
  await new Promise(resolve => setImmediate(resolve));
  const inapp = new URL(requests.find(target => new URL(target).pathname === "/inapp"));
  assert.equal(inapp.pathname, '/inapp');
  assert.equal(inapp.searchParams.get('redirect_uri'), context.location.origin + '/login');
  assert.equal(inapp.searchParams.get('nonce'), 'browser-nonce');
  console.log('Telegram in-app redirect URI and nonce passed.');
});
