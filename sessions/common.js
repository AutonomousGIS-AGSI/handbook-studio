// Small helpers shared by the session list and the session view.
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

function shorten(text, n) {
  const s = String(text || '').replace(/\s+/g, ' ').trim();
  return s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s;
}

function fmtSeconds(sec) {
  if (sec == null || isNaN(sec)) return '—';
  sec = Math.round(Number(sec));
  if (sec < 60) return `${sec} s`;
  const m = Math.floor(sec / 60), s = sec % 60;
  if (m < 60) return `${m} min ${String(s).padStart(2, '0')} s`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}

function fmtNumber(n) {
  return n == null || isNaN(n) ? '—' : Number(n).toLocaleString('en-US');
}

function fmtBytes(b) {
  if (b == null || isNaN(b)) return '—';
  const units = ['B', 'KB', 'MB', 'GB'];
  let i = 0; b = Number(b);
  while (b >= 1024 && i < units.length - 1) { b /= 1024; i += 1; }
  return `${b < 10 && i ? b.toFixed(1) : Math.round(b)} ${units[i]}`;
}

function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'UTC', timeZoneName: 'short',
  });
}

function outcomeBadge(outcome) {
  if (outcome === 'passed') return '<span class="badge pass">Passed</span>';
  if (outcome === 'failed') return '<span class="badge fail">Failed</span>';
  return `<span class="badge neutral">${esc(outcome || 'Not run')}</span>`;
}

function conditionBadge(condition) {
  return condition === 'with_handbook'
    ? '<span class="badge hb">With handbook</span>'
    : '<span class="badge neutral">Without handbook</span>';
}
