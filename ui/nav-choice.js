// 1.67.0 redesign: which navigation treatment to render. Runs before paint (not deferred), like colour-vision.js and
// appearance.js, so the bar is laid out from the first frame with no flash.
//   default / ?nav=a  Stepline: the shipped two-tier top bar with a horizontal numbered stepper.
//   ?nav=b            Segment : a compact one-row alternative, kept reachable for comparison only.
// A is the real navigation: a plain load is always A. Only an explicit ?nav=b in the address shows B.
(function () {
  'use strict';
  var pick = 'a';
  try {
    if (new URLSearchParams(location.search).get('nav') === 'b') pick = 'b';
  } catch (e) { pick = 'a'; }
  document.documentElement.setAttribute('data-nav', pick);
})();
