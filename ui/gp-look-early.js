// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Garage Pro's new look (html.gp-look-new) before the first paint, so Classic players never see it flash; garagepro.js
// (applyLook) keeps it in step after. Kept in this browser as 'gp-look'.
try { if (localStorage.getItem('gp-look') !== 'classic') document.documentElement.classList.add('gp-look-new'); }
catch (e) { document.documentElement.classList.add('gp-look-new'); }
