const DARK = '(prefers-color-scheme: dark)';

/** Runs before the first paint, so that the page does not flash in the other colours. */
export const THEME_AT_START = `(function () {
  var theme = 'system';
  try { theme = JSON.parse(localStorage.getItem('preferences-store')).state.theme || theme; } catch (e) {}
  var dark = theme === 'dark' || (theme === 'system' && matchMedia('${DARK}').matches);
  document.documentElement.classList.toggle('dark', dark);
})()`;
