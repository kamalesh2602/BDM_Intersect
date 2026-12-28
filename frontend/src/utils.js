export function displayValue(value, fallback = '—') {
  if (value === null || value === undefined) return fallback;
  if (typeof value === 'string' && value.trim() === '') return fallback;
  return value;
}

export function displayCreditDays(raw) {
  // Show original value; do not interpret meaning.
  if (raw === null || raw === undefined || String(raw).trim() === '') return 'Not recorded';
  return String(raw);
}

export function formatDate(iso, raw) {
  if (iso) return iso; // already normalized ISO
  if (raw && String(raw).trim()) return String(raw);
  return '—';
}

export function formatDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

export function formatDuration(mins, raw) {
  if (mins !== null && mins !== undefined && mins !== '') return `${mins} min`;
  if (raw !== null && raw !== undefined && String(raw).trim() !== '') return String(raw);
  return '—';
}

export function statusBadge(statusRaw) {
  const raw = (statusRaw ?? '').toString().trim();
  const s = raw.toLowerCase();
  if (!raw) return { label: 'Not recorded', className: 'bg-slate-100 text-slate-600 border-slate-200' };
  if (s === 'active') return { label: raw, className: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
  if (s === 'inactive') return { label: raw, className: 'bg-rose-50 text-rose-700 border-rose-200' };
  if (s === 'dormant') return { label: raw, className: 'bg-amber-50 text-amber-800 border-amber-200' };
  if (s === 'hold') return { label: raw, className: 'bg-sky-50 text-sky-700 border-sky-200' };
  return { label: raw, className: 'bg-slate-100 text-slate-700 border-slate-200' };
}

export function formatNumber(value) {
  if (value === null || value === undefined || value === '') return '—';
  const n = Number(value);
  if (Number.isNaN(n)) return String(value);
  return n.toLocaleString('en-IN');
}

export function formatCurrency(value) {
  if (value === null || value === undefined || value === '') return '—';
  const n = Number(value);
  if (Number.isNaN(n)) return String(value);
  return `₹${n.toLocaleString('en-IN')}`;
}
