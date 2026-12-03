// noodle's PALETTE SWITCH (owner, 2026-11-10): chevrons beside "Create a poll"
// on the start page and beside the title on a poll step through the palettes
// (noodle/pages.py PALETTES, handed in as the body's data-palettes: name ->
// theme-color). Every palette sheet is loaded and scoped to its body class, so
// a switch is one class swap. The choice is THIS BROWSER's (localStorage,
// never a cookie, never sent) and holds on both front ends; without one each
// front end shows its own default (pages.SKINS).
//
// Loaded FIRST in the body, before anything paints, so a chosen palette never
// flashes the default. The chevrons are wired by delegation: they need not
// exist yet.
var NDP_KEY = 'noodle.palette';

function ndpList() {
  try { return JSON.parse(document.body.dataset.palettes); } catch (e) { return {}; }
}

function ndpCurrent(list) {
  return Object.keys(list).find(function (p) { return document.body.classList.contains(p); });
}

// theme-color: a palette with none drops the tag (iOS then fades its bars
// over the page instead of painting a band)
function ndpTheme(color) {
  var tag = document.querySelector('meta[name="theme-color"]');
  if (!color) { if (tag) tag.remove(); return; }
  if (!tag) {
    tag = document.createElement('meta');
    tag.name = 'theme-color';
    document.head.append(tag);
  }
  tag.content = color;
}

// the start page's HEADLINE, said in each palette's own voice (owner,
// 2026-12-03: punctuation and formatting varied, "keep them on theme"; sand
// "should end with a period"; no italics). Dark's caret blinks. Fixed markup, never user text. One line at
// 4rem on a phone, so the button under it stays put.
var NDP_BRAND = {
  'noodle-sand': 'Find a time.',
  'noodle-dark': '<b>Find</b> a time<span class="nd-caret" aria-hidden="true"></span>',
  'noodle-gruvbox': 'find a <u>time</u>',
  'noodle-dracula': 'Find a time',
  'noodle-nord': '<b>Find a time.</b>',
  'noodle-catppuccin': 'Find a <b>time</b>!',
  'noodle-tokyo-night': '<u>Find</u> a <i>time</i>',
};

function ndpBrand(name) {
  var h = document.querySelector('.nd-brand');
  if (h && NDP_BRAND[name] && h.innerHTML !== NDP_BRAND[name]) h.innerHTML = NDP_BRAND[name];
}

function ndpUse(name) {
  var list = ndpList(), now = ndpCurrent(list);
  if (!Object.prototype.hasOwnProperty.call(list, name) || name === now) return;
  if (now) document.body.classList.remove(now);
  document.body.classList.add(name);
  ndpTheme(list[name]);
  ndpBrand(name);
}

function ndpStep(by) {
  var list = ndpList(), names = Object.keys(list);
  var next = names[(names.indexOf(ndpCurrent(list)) + by + names.length) % names.length];
  ndpUse(next);
  try { localStorage.setItem(NDP_KEY, next); } catch (e) { /* blocked: this visit only */ }
  // a host on their own poll saves this as the poll's palette (noodle-host.js)
  window.dispatchEvent(new CustomEvent('noodle:palette', { detail: next }));
}

(function () {
  var chosen = null;
  try { chosen = localStorage.getItem(NDP_KEY); } catch (e) { /* blocked */ }
  if (chosen) ndpUse(chosen);
  // the headline is parsed after this script: name it once it exists
  document.addEventListener('DOMContentLoaded', function () { ndpBrand(ndpCurrent(ndpList())); });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.nd-pal');
    if (b) ndpStep(b.classList.contains('prev') ? -1 : 1);
  });
})();
