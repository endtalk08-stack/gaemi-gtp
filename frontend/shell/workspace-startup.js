/* News workspace startup, independent of legacy chat sessions. */
const BACKEND_URL = window.location.hostname.endsWith('github.io')
  || window.location.hostname === 'gaemigtp-main.pages.dev'
  ? 'https://gaemi-gtp.onrender.com' : window.location.origin;

window.addEventListener('pagehide', () => {
  try { window.GaemiGTPWorkspaceShellState?.save?.(); } catch (_) { /* storage unavailable */ }
});
window.addEventListener('resize', () => {
  if (!document.body.classList.contains('right-panel-maximized')) {
    window.GaemiGTPRightPanelShell?.setPanelWidth?.();
  }
  window.GaemiGTPWorkspaceShellState?.apply?.();
});
document.addEventListener('DOMContentLoaded', () => {
  try { window.GaemiGTPWorkspaceInitializer?.initialize?.(); }
  catch (e) { console.warn('[gaemiGTP] workspace initialization warning:', e); }
  if (window.lucide) window.lucide.createIcons();
});
