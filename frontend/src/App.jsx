import { useEffect, useMemo, useRef, useState } from 'react';
import {
  completeFieldVisit,
  getBdms,
  getDashboard,
  getFieldVisit,
  getManagementOverview,
  getOutlet,
  getOutletBilling,
  getOutletFieldVisits,
  getOutletFilters,
  getOutletVisits,
  getOutlets,
  getPrioritisationMeta,
  saveFieldVisit,
  startFieldVisit,
} from './api';
import {
  displayCreditDays,
  displayValue,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatDuration,
  formatNumber,
  statusBadge,
} from './utils';

const PAGE_SIZE = 25;

function Badge({ statusRaw }) {
  const b = statusBadge(statusRaw);
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${b.className}`}>
      {b.label}
    </span>
  );
}

const PRIORITY_STYLES = {
  declining: 'border-rose-200 bg-rose-50 text-rose-800',
  inactive: 'border-amber-200 bg-amber-50 text-amber-800',
  never_billed: 'border-slate-200 bg-slate-100 text-slate-600',
  active: 'border-emerald-200 bg-emerald-50 text-emerald-700',
};

function PriorityBadge({ p }) {
  if (!p || !p.category) return null;
  return (
    <span
      title={p.reason || ''}
      className={`inline-flex items-center whitespace-nowrap rounded border px-2 py-0.5 text-xs font-medium ${PRIORITY_STYLES[p.category] || PRIORITY_STYLES.never_billed}`}
    >
      {p.category_label || p.category}
    </span>
  );
}

function Field({ label, value, mono = false }) {
  return (
    <div>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-sm text-slate-900 ${mono ? 'font-mono' : ''}`}>{value}</div>
    </div>
  );
}

function LoadingBlock({ label = 'Loading...' }) {
  return (
    <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600 shadow-panel">
      <div className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600" />
      <span>{label}</span>
    </div>
  );
}

function ErrorBlock({ title = 'Something went wrong', message, onRetry }) {
  return (
    <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
      <div className="font-semibold">{title}</div>
      {message ? <div className="mt-1 text-rose-700">{message}</div> : null}
      {onRetry ? (
        <button
          onClick={onRetry}
          className="mt-3 inline-flex items-center rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

function EmptyState({ title, message }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-8 text-center">
      <div className="text-sm font-medium text-slate-800">{title}</div>
      {message ? <div className="mt-1 text-sm text-slate-500">{message}</div> : null}
    </div>
  );
}

export default function App() {
  const [filters, setFilters] = useState({ towns: [], statuses: [], types: [] });
  const [filtersError, setFiltersError] = useState('');
  const [prioMeta, setPrioMeta] = useState(null);

  const [q, setQ] = useState('');
  const [qInput, setQInput] = useState('');
  const [town, setTown] = useState('');
  const [outletType, setOutletType] = useState('');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [assignedBdm, setAssignedBdm] = useState('');
  const [view, setView] = useState('management');
  const [dashboard, setDashboard] = useState(null);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [dashboardError, setDashboardError] = useState('');
  const [mgmt, setMgmt] = useState(null);
  const [mgmtLoading, setMgmtLoading] = useState(false);
  const [mgmtError, setMgmtError] = useState('');
  const [mgmtReloadTick, setMgmtReloadTick] = useState(0);
  const [mgmtSort, setMgmtSort] = useState({ key: 'bdm_code', dir: 'asc' });
  const [attnCategory, setAttnCategory] = useState('declining');
  const [attnBdm, setAttnBdm] = useState('');
  const [attnPreview, setAttnPreview] = useState({ items: [], total: 0, loading: false, error: '' });
  const [pendingVisitId, setPendingVisitId] = useState(null);
  const searchRef = useRef(null);
  const [page, setPage] = useState(0);

  const [outlets, setOutlets] = useState([]);
  const [total, setTotal] = useState(0);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState('');

  const [selectedCode, setSelectedCode] = useState(null);

  const [detail, setDetail] = useState(null);
  const [billing, setBilling] = useState(null);
  const [visits, setVisits] = useState(null);
  const [fieldVisits, setFieldVisits] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');

  // Visit recording workflow
  const [bdms, setBdms] = useState([]);
  const [bdmsLoading, setBdmsLoading] = useState(false);
  const [visitPanelOpen, setVisitPanelOpen] = useState(false);
  const [selectedBdm, setSelectedBdm] = useState('');
  const [activeVisit, setActiveVisit] = useState(null); // in-progress visit object
  const [visitForm, setVisitForm] = useState(null);
  const [visitBusy, setVisitBusy] = useState(false);
  const [visitMsg, setVisitMsg] = useState(null); // {type:'success'|'error'|'info', text, errors?}

  // Debounce search input
  useEffect(() => {
    const t = setTimeout(() => {
      setPage(0);
      setQ(qInput);
    }, 300);
    return () => clearTimeout(t);
  }, [qInput]);

  useEffect(() => {
    let mounted = true;
    getOutletFilters()
      .then((data) => {
        if (!mounted) return;
        setFilters({
          towns: Array.isArray(data.towns) ? data.towns : [],
          statuses: Array.isArray(data.statuses) ? data.statuses : [],
          types: Array.isArray(data.types) ? data.types : [],
          town_options: Array.isArray(data.town_options) ? data.town_options : [],
          status_options: Array.isArray(data.status_options) ? data.status_options : [],
          type_options: Array.isArray(data.type_options) ? data.type_options : [],
          status_has_blank: !!data.status_has_blank,
        });
      })
      .catch((e) => {
        if (!mounted) return;
        // Non-blocking: filters can still be typed/omitted, list works.
        setFiltersError(e.message || 'Failed to load filters');
      });
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    let mounted = true;
    getPrioritisationMeta()
      .then((data) => { if (mounted) setPrioMeta(data); })
      .catch(() => { /* Non-blocking: prioritisation badges degrade gracefully. */ });
    return () => { mounted = false; };
  }, []);

  // Global BDM context, shared by the dashboard and the visit workflow.
  useEffect(() => {
    let mounted = true;
    setBdmsLoading(true);
    getBdms()
      .then((data) => { if (mounted) setBdms(Array.isArray(data.items) ? data.items : []); })
      .catch((e) => { if (mounted) setVisitMsg({ type: 'error', text: e.message || 'Failed to load BDM list' }); })
      .finally(() => { if (mounted) setBdmsLoading(false); });
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    if (!selectedBdm) { setDashboard(null); setDashboardError(''); return; }
    let mounted = true;
    setDashboardLoading(true);
    setDashboardError('');
    getDashboard(selectedBdm)
      .then((data) => { if (mounted) setDashboard(data); })
      .catch((e) => { if (mounted) { setDashboard(null); setDashboardError(e.message || 'Failed to load dashboard'); } })
      .finally(() => { if (mounted) setDashboardLoading(false); });
    return () => { mounted = false; };
  }, [selectedBdm, view]);

  // Management Overview data: fetched when landing on or returning to Management Overview.
  useEffect(() => {
    if (view !== 'management') return;
    let mounted = true;
    setMgmtLoading(true);
    setMgmtError('');
    getManagementOverview()
      .then((data) => { if (mounted) setMgmt(data); })
      .catch((e) => { if (mounted) setMgmtError(e.message || 'Failed to load management overview'); })
      .finally(() => { if (mounted) setMgmtLoading(false); });
    return () => { mounted = false; };
  }, [view, mgmtReloadTick]);

  // Attention overview preview reuses /outlets filtering + prioritisation classification.
  useEffect(() => {
    if (view !== 'management') return;
    let mounted = true;
    setAttnPreview((prev) => ({ ...prev, loading: true, error: '' }));
    getOutlets({ priority: attnCategory, assignedBdm: attnBdm || undefined, limit: 6, offset: 0 })
      .then((data) => { if (mounted) setAttnPreview({ items: Array.isArray(data.items) ? data.items : [], total: data.total || 0, loading: false, error: '' }); })
      .catch((e) => { if (mounted) setAttnPreview({ items: [], total: 0, loading: false, error: e.message || 'Failed to load attention outlets' }); });
    return () => { mounted = false; };
  }, [view, attnCategory, attnBdm, mgmtReloadTick]);

  const listRequestSeq = useRef(0);
  const loadOutlets = async () => {
    const seq = ++listRequestSeq.current;
    setListLoading(true);
    setListError('');
    try {
      const data = await getOutlets({ q, town, outletType, status, priority, assignedBdm, limit: PAGE_SIZE, offset: page * PAGE_SIZE });
      if (seq !== listRequestSeq.current) return;
      setOutlets(Array.isArray(data.items) ? data.items : []);
      setTotal(Number(data.total || 0));
    } catch (e) {
      if (seq !== listRequestSeq.current) return;
      setListError(e.message || 'Failed to load outlets');
      setOutlets([]);
      setTotal(0);
    } finally {
      if (seq === listRequestSeq.current) setListLoading(false);
    }
  };

  useEffect(() => {
    loadOutlets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, town, outletType, status, priority, assignedBdm, page]);

  const resetVisitState = () => {
    setVisitPanelOpen(false);
    setActiveVisit(null);
    setVisitForm(null);
    setVisitMsg(null);
    setVisitBusy(false);
  };

  const makeVisitForm = (visit) => {
    const template = visit?.checklist_template || [];
    const existing = new Map((visit?.checklist || []).map((c) => [c.item_key, c]));
    return {
      main_issue: visit?.main_issue ?? '',
      agreed_action: visit?.agreed_action ?? '',
      payment_collected: visit?.payment_collected ?? '',
      next_order_units: visit?.next_order_units ?? '',
      next_order_value: visit?.next_order_value ?? '',
      follow_up_date: visit?.follow_up_date ?? '',
      remarks: visit?.remarks ?? '',
      checklist: template.map((t) => {
        const ex = existing.get(t.key);
        return {
          item_key: t.key,
          question: t.question,
          response: ex?.response || 'not_applicable',
          note: ex?.note ?? '',
        };
      }),
    };
  };

  const loadFieldVisits = async (code) => {
    try {
      const fv = await getOutletFieldVisits(code);
      setFieldVisits(fv);
      return fv;
    } catch (e) {
      // keep outlet details usable even if field-visits fail
      const fallback = { count: 0, items: [], error: e.message || 'Failed to load field visits' };
      setFieldVisits(fallback);
      return fallback;
    }
  };

  useEffect(() => {
    if (!selectedCode) {
      setDetail(null); setBilling(null); setVisits(null); setFieldVisits(null); setDetailError('');
      resetVisitState();
      return;
    }
    let mounted = true;
    setDetailLoading(true);
    setDetailError('');
    resetVisitState();
    Promise.all([
      getOutlet(selectedCode),
      getOutletBilling(selectedCode),
      getOutletVisits(selectedCode),
      getOutletFieldVisits(selectedCode),
    ])
      .then(([d, b, v, fv]) => {
        if (!mounted) return;
        setDetail(d);
        setBilling(b);
        setVisits(v);
        setFieldVisits(fv);
      })
      .catch((e) => {
        if (!mounted) return;
        setDetailError(e.message || 'Failed to load outlet details');
        setDetail(null); setBilling(null); setVisits(null); setFieldVisits(null);
      })
      .finally(() => { if (mounted) setDetailLoading(false); });
    return () => { mounted = false; };
  }, [selectedCode]);

  // Continue an in-progress visit launched from the dashboard quick action.
  useEffect(() => {
    if (!pendingVisitId || !selectedCode) return;
    let mounted = true;
    getFieldVisit(pendingVisitId)
      .then((v) => {
        if (!mounted) return;
        setActiveVisit(v);
        setVisitForm(makeVisitForm(v));
        setVisitPanelOpen(true);
        if (v.bdm_code) setSelectedBdm(v.bdm_code);
        setVisitMsg({ type: 'info', text: `Loaded in-progress visit ID ${v.id} for ${v.outlet_code}.` });
        setPendingVisitId(null);
      })
      .catch((e) => {
        if (!mounted) return;
        setPendingVisitId(null);
        setVisitMsg({ type: 'error', text: e.message || 'Failed to load visit' });
      });
    return () => { mounted = false; };
  }, [pendingVisitId, selectedCode]);

  const ensureBdmsLoaded = async () => {
    if (bdms.length > 0 || bdmsLoading) return;
    setBdmsLoading(true);
    try {
      const data = await getBdms();
      setBdms(Array.isArray(data.items) ? data.items : []);
    } catch (e) {
      setVisitMsg({ type: 'error', text: e.message || 'Failed to load BDM list' });
    } finally {
      setBdmsLoading(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const showingFrom = total === 0 ? 0 : page * PAGE_SIZE + 1;
  const showingTo = Math.min(total, page * PAGE_SIZE + outlets.length);

  const statusOptions = useMemo(() => {
    // Prefer normalized options from API (collapses case/whitespace-only duplicates).
    if (Array.isArray(filters.status_options)) {
      const hasNull = !!filters.status_has_blank || (filters.statuses || []).some((s) => s === null || String(s).trim() === '');
      return {
        values: filters.status_options.map((o) => ({ value: o.key, label: o.label })),
        hasNull,
      };
    }
    const opts = [];
    let hasNull = false;
    for (const s of (filters.statuses || [])) {
      if (s === null || s === undefined || String(s).trim() === '') hasNull = true;
      else opts.push(s);
    }
    const seen = new Set();
    const uniq = [];
    for (const o of opts) { const k = String(o); if (!seen.has(k)) { seen.add(k); uniq.push(o); } }
    return { values: uniq.map((s) => ({ value: s, label: s })), hasNull };
  }, [filters]);

  const townOptions = useMemo(() => {
    if (Array.isArray(filters.town_options) && filters.town_options.length > 0) {
      return filters.town_options.map((o) => ({ value: o.key, label: o.label }));
    }
    return (filters.towns || []).map((t) => ({ value: t, label: t }));
  }, [filters]);

  const outletTypeOptions = useMemo(() => {
    if (Array.isArray(filters.type_options) && filters.type_options.length > 0) {
      return filters.type_options.map((o) => ({ value: o.key, label: o.label }));
    }
    return (filters.types || []).map((t) => ({ value: t, label: t }));
  }, [filters]);

  const onSelectOutlet = (code) => {
    setSelectedCode(code);
  };

  const clearFilters = () => {
    setQInput('');
    setQ('');
    setTown('');
    setOutletType('');
    setStatus('');
    setPriority('');
    setAssignedBdm('');
    setPage(0);
  };

  const openExplorer = (opts = {}) => {
    if (opts.clear) clearFilters();
    if (opts.priority) { setPriority(opts.priority); setAssignedBdm(selectedBdm); }
    if (opts.assignedBdm) setAssignedBdm(opts.assignedBdm);
    if (opts.outletCode) setSelectedCode(opts.outletCode);
    setView('explorer');
    if (opts.focusSearch) {
      setTimeout(() => searchRef.current?.focus(), 50);
    }
  };

  const continueVisit = (visit) => {
    setSelectedCode(visit.outlet_code);
    setPendingVisitId(visit.id);
    setView('explorer');
  };

  const openVisitHistory = () => {
    const latest = dashboard?.today?.completed?.[0] || dashboard?.today?.in_progress?.[0];
    if (latest) openExplorer({ outletCode: latest.outlet_code });
    else openExplorer({ focusSearch: true });
  };

  const toggleMgmtSort = (key) => {
    setMgmtSort((prev) => {
      if (prev.key === key) return { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' };
      return { key, dir: key === 'bdm_code' ? 'asc' : 'desc' };
    });
  };

  const openBdmDashboard = (code) => {
    setSelectedBdm(code);
    setView('dashboard');
  };

  const resetExplorerFiltersForJump = () => {
    setQ('');
    setQInput('');
    setTown('');
    setOutletType('');
    setStatus('');
  };

  const openAttentionList = (catKey, bdmCode) => {
    resetExplorerFiltersForJump();
    setPriority(catKey);
    setAssignedBdm(bdmCode || '');
    setPage(0);
    setView('explorer');
  };

  const openAttentionOutlet = (outletCode) => {
    resetExplorerFiltersForJump();
    setPriority(attnCategory);
    setAssignedBdm(attnBdm || '');
    setPage(0);
    setSelectedCode(outletCode);
    setView('explorer');
  };

  const renderManagement = () => {
    if (mgmtError) {
      return (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-panel">
          <ErrorBlock title="Could not load management overview" message={mgmtError} onRetry={() => setMgmtReloadTick((t) => t + 1)} />
        </div>
      );
    }
    if (!mgmt || !mgmt.found) {
      return <LoadingBlock label="Loading management overview..." />;
    }

    const s = mgmt.summary;
    const metrics = [
      { label: 'Total BDMs', value: s.total_bdms, hint: `${s.unmapped_outlets} unmapped outlet(s)` },
      { label: 'Total assigned outlets', value: s.assigned_outlets, hint: `${s.total_outlets} outlets in directory` },
      { label: 'Completed visits today', value: s.completed_visits_today, hint: `${mgmt.local_date} (Asia/Kolkata)` },
      { label: 'In-progress visits', value: s.in_progress_visits, hint: `${s.in_progress_started_today} started today` },
      { label: 'Remaining assigned outlets', value: s.remaining_assigned_outlets, hint: 'No completed visit today by assigned BDM' },
      { label: 'Outlets requiring attention', value: s.attention_outlets, hint: 'Declining + Inactive + Never billed' },
    ];

    const mgmtColumns = [
      { key: 'bdm_code', label: 'BDM', align: 'left' },
      { key: 'assigned_outlets', label: 'Assigned', align: 'right' },
      { key: 'completed_today', label: 'Completed Today', align: 'right' },
      { key: 'in_progress', label: 'In Progress', align: 'right' },
      { key: 'remaining', label: 'Remaining', align: 'right' },
      { key: 'attention', label: 'Attention', align: 'right' },
    ];

    const sortedBdms = [...mgmt.bdms].sort((a, b) => {
      let cmp = 0;
      if (mgmtSort.key === 'bdm_code') {
        cmp = a.bdm_code.localeCompare(b.bdm_code);
      } else {
        cmp = (a[mgmtSort.key] || 0) - (b[mgmtSort.key] || 0);
      }
      if (cmp === 0) cmp = a.bdm_code.localeCompare(b.bdm_code);
      return mgmtSort.dir === 'asc' ? cmp : -cmp;
    });

    const selectedBdmForAttn = attnBdm ? mgmt.bdms.find((b) => b.bdm_code === attnBdm) : null;
    const categoryCards = mgmt.attention.categories.map((c) => ({
      ...c,
      displayCount: selectedBdmForAttn ? (selectedBdmForAttn.attention_counts[c.key] || 0) : c.count,
      style: PRIORITY_STYLES[c.key],
    }));

    return (
      <div className="space-y-5">
        <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Management Overview</h2>
              <p className="mt-1 text-sm text-slate-600">Overall field operations across all {s.total_bdms} BDMs. Click any BDM row to open their BDM Dashboard.</p>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
              <span>Today ({mgmt.local_timezone}): <span className="font-medium text-slate-800">{mgmt.local_date}</span></span>
              <button onClick={() => setMgmtReloadTick((t) => t + 1)} disabled={mgmtLoading} className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60">
                {mgmtLoading ? 'Refreshing...' : 'Refresh'}
              </button>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 p-5 sm:grid-cols-3 xl:grid-cols-6">
            {metrics.map((m) => (
              <div key={m.label} className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
                <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{m.label}</div>
                <div className="mt-1 text-2xl font-semibold text-slate-900">{m.value}</div>
                <div className="mt-1 text-xs text-slate-500">{m.hint}</div>
              </div>
            ))}
          </div>
          <div className="border-t border-slate-100 px-5 py-2.5 text-xs text-slate-500">
            Field visits only (completed and in-progress shown separately); imported historical visits are excluded. Remaining totals are the sum of each BDM's remaining assigned outlets.
          </div>
        </div>

        {/* BDM Performance Overview */}
        <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
          <div className="border-b border-slate-200 px-5 py-4">
            <h3 className="text-sm font-semibold text-slate-900">BDM performance overview</h3>
            <p className="mt-1 text-xs text-slate-500">Includes all BDMs even with zero visits. Click a column header to sort, or a row to open the BDM Dashboard.</p>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50">
                <tr>
                  {mgmtColumns.map((col) => (
                    <th key={col.key} className={`px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-600 ${col.align === 'right' ? 'text-right' : 'text-left'}`}>
                      <button
                        onClick={() => toggleMgmtSort(col.key)}
                        className={`inline-flex items-center gap-1 uppercase tracking-wide hover:text-slate-900 ${mgmtSort.key === col.key ? 'text-brand-800' : ''}`}
                        aria-sort={mgmtSort.key === col.key ? (mgmtSort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      >
                        {col.label}
                        <span className="text-[10px]">{mgmtSort.key === col.key ? (mgmtSort.dir === 'asc' ? '▲' : '▼') : '↕'}</span>
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {sortedBdms.map((b) => (
                  <tr
                    key={b.bdm_code}
                    onClick={() => openBdmDashboard(b.bdm_code)}
                    className="cursor-pointer hover:bg-brand-50"
                    title={`Open BDM Dashboard for ${b.name} (${b.bdm_code})`}
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{b.name} <span className="font-mono text-xs font-normal text-slate-500">({b.bdm_code})</span></div>
                      <div className="text-xs text-slate-500">{b.territory} territory</div>
                    </td>
                    <td className="px-4 py-3 text-right text-slate-700">{b.assigned_outlets}</td>
                    <td className="px-4 py-3 text-right font-medium text-emerald-700">{b.completed_today}</td>
                    <td className="px-4 py-3 text-right font-medium text-amber-700">{b.in_progress}</td>
                    <td className="px-4 py-3 text-right text-slate-700">{b.remaining}</td>
                    <td
                      className="px-4 py-3 text-right font-semibold text-slate-900"
                      title={`Declining: ${b.attention_counts.declining} • Inactive: ${b.attention_counts.inactive} • Never billed: ${b.attention_counts.never_billed}`}
                    >
                      {b.attention}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-slate-100 px-5 py-2.5 text-xs text-slate-500">
            Attention = Declining + Inactive + Never billed for the BDM's assigned outlets (hover an Attention count for the breakdown).
          </div>
        </div>

        {/* Attention Overview */}
        <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
          <div className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Attention overview</h3>
              <p className="mt-1 text-xs text-slate-500">Consolidated outlets needing attention by existing billing priority category and responsible BDM.</p>
            </div>
            <div className="w-full sm:w-auto">
              <label htmlFor="attn-bdm-filter" className="mb-1 block text-xs font-medium text-slate-600">Responsible BDM</label>
              <select
                id="attn-bdm-filter"
                value={attnBdm}
                onChange={(e) => setAttnBdm(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100 sm:w-auto"
              >
                <option value="">All BDMs</option>
                {mgmt.bdms.map((b) => (
                  <option key={b.bdm_code} value={b.bdm_code}>{b.bdm_code} — {b.name} ({b.territory})</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 p-5 sm:grid-cols-3">
            {categoryCards.map((c) => {
              const active = attnCategory === c.key;
              return (
                <button
                  key={c.key}
                  onClick={() => setAttnCategory(c.key)}
                  className={`rounded-lg border px-4 py-3 text-left transition ${active ? 'border-brand-600 bg-brand-50 ring-1 ring-brand-200' : 'border-slate-200 bg-white hover:bg-slate-50'}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${c.style}`}>{c.label}</span>
                    <span className="text-2xl font-semibold text-slate-900">{c.displayCount}</span>
                  </div>
                  <div className="mt-2 text-xs text-slate-500">
                    {selectedBdmForAttn ? `Assigned to ${selectedBdmForAttn.name}` : 'Across all BDMs'} • Click to preview
                  </div>
                </button>
              );
            })}
          </div>

          <div className="border-t border-slate-100 px-5 pt-4 pb-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-medium text-slate-800">
                {mgmt.attention.categories.find((c) => c.key === attnCategory)?.label} outlets
                <span className="ml-2 text-xs font-normal text-slate-500">({attnPreview.total} matching {selectedBdmForAttn ? `for ${selectedBdmForAttn.name}` : 'across all BDMs'})</span>
              </div>
              <button
                onClick={() => openAttentionList(attnCategory, attnBdm)}
                className="rounded-md bg-brand-700 px-3 py-2 text-xs font-medium text-white hover:bg-brand-900"
              >
                View all {attnPreview.total} filtered outlets
              </button>
            </div>
            {attnPreview.error ? (
              <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">{attnPreview.error}</div>
            ) : attnPreview.loading ? (
              <LoadingBlock label="Loading attention outlets..." />
            ) : attnPreview.items.length === 0 ? (
              <p className="text-sm text-slate-500">No outlets in this category for the selected BDM.</p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Outlet</th>
                      <th className="px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Town</th>
                      <th className="px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Category</th>
                      <th className="px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Responsible BDM</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {attnPreview.items.map((o) => (
                      <tr key={o.outlet_code} onClick={() => openAttentionOutlet(o.outlet_code)} className="cursor-pointer hover:bg-brand-50" title={`Open ${o.outlet_code} profile in Outlet Explorer`}>
                        <td className="px-3 py-2.5">
                          <span className="font-mono text-xs text-slate-500">{o.outlet_code}</span>{' '}
                          <span className="font-medium text-slate-900">{displayValue(o.outlet_name)}</span>
                          {o.priority?.reason ? <div className="mt-0.5 text-xs text-slate-500">{o.priority.reason}</div> : null}
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-slate-700">{displayValue(o.town_canonical || o.town_raw)}</td>
                        <td className="px-3 py-2.5"><PriorityBadge p={o.priority} /></td>
                        <td className="px-3 py-2.5 text-slate-700">
                          {o.assigned_bdm_name ? (
                            <>
                              <div className="font-medium text-slate-900">{o.assigned_bdm_name}</div>
                              <div className="font-mono text-xs text-slate-500">{o.assigned_bdm_code}</div>
                            </>
                          ) : <span className="text-slate-500">Unmapped</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  const openStartVisit = async () => {
    setVisitMsg(null);
    setVisitPanelOpen(true);
    await ensureBdmsLoaded();
  };

  const handleStartVisit = async () => {
    if (!selectedCode) return;
    if (!selectedBdm) {
      setVisitMsg({ type: 'error', text: 'Select a BDM before starting the visit.' });
      return;
    }
    setVisitBusy(true);
    setVisitMsg(null);
    try {
      const visit = await startFieldVisit({ outlet_code: selectedCode, bdm_code: selectedBdm });
      setActiveVisit(visit);
      setVisitForm(makeVisitForm(visit));
      setVisitPanelOpen(true);
      setVisitMsg({ type: 'success', text: `Visit started (check-in recorded at ${formatDateTime(visit.check_in_at)} UTC).` });
      await loadFieldVisits(selectedCode);
    } catch (e) {
      // If duplicate active visit exists, offer/load it.
      const detailMsg = e?.data?.detail;
      if (detailMsg && typeof detailMsg === 'object' && detailMsg.active_visit_id) {
        try {
          const existing = await getFieldVisit(detailMsg.active_visit_id);
          setActiveVisit(existing);
          setVisitForm(makeVisitForm(existing));
          setSelectedBdm(existing.bdm_code || selectedBdm);
          setVisitMsg({ type: 'info', text: `An in-progress visit already exists for this BDM and outlet (ID ${detailMsg.active_visit_id}). Loaded it so you can continue.` });
        } catch {
          setVisitMsg({
            type: 'error',
            text: `${detailMsg.message} (Active visit ID: ${detailMsg.active_visit_id})`,
          });
        }
      } else {
        setVisitMsg({ type: 'error', text: e.message || 'Failed to start visit' });
      }
    } finally {
      setVisitBusy(false);
    }
  };

  const updateVisitField = (field, value) => {
    setVisitForm((prev) => ({ ...prev, [field]: value }));
  };

  const updateChecklistItem = (itemKey, patch) => {
    setVisitForm((prev) => ({
      ...prev,
      checklist: prev.checklist.map((it) => (it.item_key === itemKey ? { ...it, ...patch } : it)),
    }));
  };

  const buildVisitPayload = () => {
    const cleanNum = (v) => (v === '' || v === null || v === undefined ? null : v);
    return {
      main_issue: visitForm.main_issue,
      agreed_action: visitForm.agreed_action,
      payment_collected: cleanNum(visitForm.payment_collected),
      next_order_units: cleanNum(visitForm.next_order_units),
      next_order_value: cleanNum(visitForm.next_order_value),
      follow_up_date: visitForm.follow_up_date || null,
      remarks: visitForm.remarks,
      checklist: visitForm.checklist.map((c) => ({
        item_key: c.item_key,
        response: c.response,
        note: c.note,
      })),
    };
  };

  const handleSaveProgress = async () => {
    if (!activeVisit) return;
    setVisitBusy(true);
    setVisitMsg(null);
    try {
      const payload = buildVisitPayload();
      const updated = await saveFieldVisit(activeVisit.id, payload);
      setActiveVisit(updated);
      setVisitForm(makeVisitForm(updated));
      setVisitMsg({ type: 'success', text: 'Visit progress saved.' });
      await loadFieldVisits(selectedCode);
    } catch (e) {
      const errs = e?.data?.detail?.errors;
      setVisitMsg({ type: 'error', text: e?.data?.detail?.message || e.message || 'Failed to save visit', errors: Array.isArray(errs) ? errs : null });
    } finally {
      setVisitBusy(false);
    }
  };

  const handleCompleteVisit = async () => {
    if (!activeVisit) return;
    const ok = window.confirm('Complete this visit? After completion it cannot be edited.');
    if (!ok) return;
    setVisitBusy(true);
    setVisitMsg(null);
    try {
      const payload = buildVisitPayload();
      const completed = await completeFieldVisit(activeVisit.id, payload);
      setActiveVisit(completed);
      setVisitForm(makeVisitForm(completed));
      setVisitMsg({ type: 'success', text: `Visit completed. Duration: ${completed.duration_minutes ?? 0} minute(s).` });
      await loadFieldVisits(selectedCode);
    } catch (e) {
      const errs = e?.data?.detail?.errors;
      setVisitMsg({ type: 'error', text: e?.data?.detail?.message || e.message || 'Failed to complete visit', errors: Array.isArray(errs) ? errs : null });
    } finally {
      setVisitBusy(false);
    }
  };

  const renderDashboard = () => {
    if (!selectedBdm) {
      return (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-panel">
          <h2 className="text-base font-semibold text-slate-900">BDM Dashboard</h2>
          <p className="mt-2 text-sm text-slate-600">
            Select a BDM in the top bar to view their territory, today's visit activity and outlets needing attention.
          </p>
          <button
            onClick={() => openExplorer({ focusSearch: true })}
            className="mt-4 rounded-md bg-brand-700 px-3 py-2 text-sm font-medium text-white hover:bg-brand-900"
          >
            Find an outlet
          </button>
        </div>
      );
    }
    if (dashboardError) {
      return (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-panel">
          <ErrorBlock title="Could not load dashboard" message={dashboardError} onRetry={() => setSelectedBdm('')} />
          <p className="mt-3 text-xs text-slate-500">Re-select the BDM in the top bar to retry.</p>
        </div>
      );
    }
    const d = dashboard;
    if (!d || !d.found) {
      return <LoadingBlock label="Loading BDM dashboard..." />;
    }
    const reliable = !!d.assignment?.reliable;
    const metrics = [
      { label: 'Assigned outlets', value: reliable ? d.overview.assigned_outlet_count : '—', hint: reliable ? d.bdm.territory : 'Mapping not reliable' },
      { label: 'Completed today', value: d.today.completed_visits, hint: `${d.local_date} (${d.local_timezone || 'Asia/Kolkata'})` },
      { label: 'In progress', value: d.today.in_progress_visits, hint: `${d.today.in_progress_started_today} started today` },
      { label: 'Remaining assigned', value: reliable ? d.today.remaining_assigned_outlets : '—', hint: 'No completed visit today' },
    ];
    const attentionRows = [
      { key: 'declining', label: 'Declining', count: d.attention.counts.declining, style: PRIORITY_STYLES.declining },
      { key: 'inactive', label: 'Inactive', count: d.attention.counts.inactive, style: PRIORITY_STYLES.inactive },
      { key: 'never_billed', label: 'Never billed', count: d.attention.counts.never_billed, style: PRIORITY_STYLES.never_billed },
    ];
    const inProgress = d.today.in_progress || [];
    const completed = d.today.completed || [];

    return (
      <div className="space-y-5">
        <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">BDM Dashboard</h2>
              <p className="mt-1 text-sm text-slate-600">
                <span className="font-medium text-slate-900">{d.bdm.name}</span>{' '}
                <span className="font-mono text-xs text-slate-500">({d.bdm.bdm_code})</span>
                {d.bdm.territory ? ` • ${d.bdm.territory} territory` : ''}
              </p>
            </div>
            <div className="text-xs text-slate-500">Today ({d.local_timezone || 'Asia/Kolkata'}): {d.local_date} • BDM selected manually</div>
          </div>
          <div className="grid grid-cols-2 gap-3 p-5 lg:grid-cols-4">
            {metrics.map((m) => (
              <div key={m.label} className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
                <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{m.label}</div>
                <div className="mt-1 text-2xl font-semibold text-slate-900">{m.value}</div>
                <div className="mt-1 text-xs text-slate-500">{m.hint}</div>
              </div>
            ))}
          </div>
          {d.today.completed_outside_assignment > 0 ? (
            <div className="border-t border-slate-100 px-5 py-2 text-xs text-amber-700">
              {d.today.completed_outside_assignment} completed visit(s) today were outside the mapped territory and are counted in completed visits, not in remaining assigned outlets.
            </div>
          ) : null}
          <div className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
            {reliable ? d.assignment.basis : `Assigned counts unavailable (${d.assignment.unmapped_outlet_count} unmapped outlet(s)).`}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-200 bg-white shadow-panel lg:col-span-5">
            <div className="border-b border-slate-200 px-5 py-4">
              <h3 className="text-sm font-semibold text-slate-900">Outlets needing attention</h3>
              <p className="mt-1 text-xs text-slate-500">Assigned outlets by billing priority. Click a row to open the filtered list.</p>
            </div>
            <div className="divide-y divide-slate-100">
              {attentionRows.map((r) => (
                <button
                  key={r.key}
                  onClick={() => openExplorer({ priority: r.key })}
                  disabled={!reliable}
                  className="flex w-full items-center justify-between px-5 py-3 text-left hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <span className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${r.style}`}>{r.label}</span>
                  <span className="text-sm font-semibold text-slate-900">{reliable ? r.count : '—'}</span>
                </button>
              ))}
            </div>
            {d.attention.examples.length > 0 ? (
              <div className="border-t border-slate-200 px-5 py-3">
                <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Top examples</div>
                <div className="mt-2 space-y-2">
                  {d.attention.examples.map((ex) => (
                    <button
                      key={`${ex.category}-${ex.outlet_code}`}
                      onClick={() => openExplorer({ outletCode: ex.outlet_code })}
                      className="flex w-full items-start justify-between gap-2 rounded-md border border-slate-100 px-3 py-2 text-left text-xs hover:bg-slate-50"
                      title={ex.reason}
                    >
                      <span>
                        <span className="font-mono text-slate-500">{ex.outlet_code}</span>{' '}
                        <span className="font-medium text-slate-800">{displayValue(ex.outlet_name)}</span>
                        <span className="block text-slate-500">{displayValue(ex.town_canonical || ex.town_raw)}</span>
                      </span>
                      <span className="shrink-0 font-medium text-slate-600">{CATEGORY_LABEL_FOR_EXAMPLE[ex.category]}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white shadow-panel lg:col-span-7">
            <div className="border-b border-slate-200 px-5 py-4">
              <h3 className="text-sm font-semibold text-slate-900">Today's activity</h3>
              <p className="mt-1 text-xs text-slate-500">Field visits only; imported historical visits are not included.</p>
            </div>
            <div className="space-y-4 px-5 py-4">
              <div>
                <div className="text-xs font-medium uppercase tracking-wide text-slate-500">In progress ({inProgress.length})</div>
                {inProgress.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">No visit currently in progress.</p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {inProgress.map((v) => (
                      <div key={v.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm">
                        <div>
                          <span className="font-mono text-xs text-slate-500">{v.outlet_code}</span>{' '}
                          <span className="font-medium text-slate-900">{displayValue(v.outlet_name)}</span>
                          <div className="text-xs text-slate-600">Check-in: {formatDateTime(v.check_in_at)} UTC{v.started_today ? '' : ' (carried over)'}</div>
                        </div>
                        <button
                          onClick={() => continueVisit(v)}
                          className="rounded-md bg-brand-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-900"
                        >
                          Continue visit
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Completed today ({completed.length})</div>
                {completed.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">No completed field visits today.</p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {completed.map((v) => (
                      <button
                        key={v.id}
                        onClick={() => openExplorer({ outletCode: v.outlet_code })}
                        className="flex w-full flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 text-left text-sm hover:bg-slate-50"
                      >
                        <div>
                          <span className="font-mono text-xs text-slate-500">{v.outlet_code}</span>{' '}
                          <span className="font-medium text-slate-900">{displayValue(v.outlet_name)}</span>
                          <div className="text-xs text-slate-600">Check-in: {formatDateTime(v.check_in_at)} UTC • {v.duration_minutes != null ? `${v.duration_minutes} min` : '—'}</div>
                        </div>
                        <span className="text-xs font-medium text-emerald-700">Completed</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
          <div className="border-b border-slate-200 px-5 py-4">
            <h3 className="text-sm font-semibold text-slate-900">Quick actions</h3>
          </div>
          <div className="flex flex-wrap gap-3 px-5 py-4">
            <button onClick={() => openExplorer({})} className="rounded-md bg-brand-700 px-3 py-2 text-sm font-medium text-white hover:bg-brand-900">Open Outlet Explorer</button>
            <button onClick={() => openExplorer({ focusSearch: true })} className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">Find an outlet</button>
            {inProgress[0] ? (
              <button onClick={() => continueVisit(inProgress[0])} className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900 hover:bg-amber-100">Continue visit ({inProgress[0].outlet_code})</button>
            ) : null}
            <button onClick={openVisitHistory} className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">View visit history</button>
          </div>
        </div>
      </div>
    );
  };

  const CATEGORY_LABEL_FOR_EXAMPLE = { declining: 'Declining', inactive: 'Inactive', never_billed: 'Never billed', active: 'Active' };

  return (
    <div className="min-h-screen bg-[#f6f8fb] text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div>
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-700 text-sm font-bold text-white">OV</div>
              <div>
                <h1 className="text-lg font-semibold tracking-tight text-slate-900">Outlet Visit Manager</h1>
                <p className="text-sm text-slate-500">BDM dashboard &amp; outlet explorer / Tamil Nadu distribution</p>
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-3">
            <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 p-1">
              <button
                onClick={() => setView('management')}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${view === 'management' ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
              >
                Management Overview
              </button>
              <button
                onClick={() => setView('dashboard')}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${view === 'dashboard' ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
              >
                BDM Dashboard
              </button>
              <button
                onClick={() => setView('explorer')}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${view === 'explorer' ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
              >
                Outlet Explorer
              </button>
            </div>
            <div className="w-full sm:w-auto">
              <label className="sr-only" htmlFor="global-bdm">Selected BDM</label>
              <select
                id="global-bdm"
                value={selectedBdm}
                onChange={(e) => setSelectedBdm(e.target.value)}
                disabled={bdmsLoading}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100 sm:w-auto"
              >
                <option value="">{bdmsLoading ? 'Loading BDMs...' : 'Select BDM'}</option>
                {bdms.map((b) => (
                  <option key={b.bdm_code} value={b.bdm_code}>{b.bdm_code} — {b.name} ({b.territory})</option>
                ))}
              </select>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1600px] px-4 py-5 sm:px-6">
        {view === 'management' ? renderManagement() : null}
        {view === 'dashboard' ? renderDashboard() : null}
        {view === 'explorer' ? (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          {/* Left: directory */}
          <section className="xl:col-span-7">
            <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
              <div className="border-b border-slate-200 px-5 py-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">Outlets</h2>
                    <p className="mt-1 text-sm text-slate-500">Search and select an outlet to view billing and visit history.</p>
                  </div>
                  <div className="text-sm text-slate-500">
                    {listLoading ? 'Loading...' : `${total.toLocaleString('en-IN')} outlet${total === 1 ? '' : 's'}`}
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
                  <div className="lg:col-span-3">
                    <label className="mb-1 block text-xs font-medium text-slate-600">Search</label>
                    <input
                      ref={searchRef}
                      type="text"
                      value={qInput}
                      onChange={(e) => { setQInput(e.target.value); setPage(0); }}
                      placeholder="Search by outlet name or code"
                      className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    />
                  </div>
                  <div className="lg:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-600">Town</label>
                    <select
                      value={town}
                      onChange={(e) => { setTown(e.target.value); setPage(0); }}
                      className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    >
                      <option value="">All towns</option>
                      {townOptions.map((t) => (
                        <option key={t.value} value={t.value}>{t.label}</option>
                      ))}
                    </select>
                  </div>
                  <div className="lg:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-600">Outlet type</label>
                    <select
                      value={outletType}
                      onChange={(e) => { setOutletType(e.target.value); setPage(0); }}
                      className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    >
                      <option value="">All outlet types</option>
                      {outletTypeOptions.map((t) => (
                        <option key={t.value} value={t.value}>{t.label}</option>
                      ))}
                    </select>
                  </div>
                  <div className="lg:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-600">Status</label>
                    <select
                      value={status}
                      onChange={(e) => { setStatus(e.target.value); setPage(0); }}
                      className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    >
                      <option value="">All statuses</option>
                      {statusOptions.values.map((s) => (
                        <option key={s.value} value={s.value}>{s.label}</option>
                      ))}
                      {statusOptions.hasNull ? <option value="__BLANK__">Not recorded (blank)</option> : null}
                    </select>
                  </div>
                  <div className="lg:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-600">Priority</label>
                    <select
                      value={priority}
                      onChange={(e) => { setPriority(e.target.value); setPage(0); }}
                      title="Prioritisation from monthly billing history"
                      className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    >
                      <option value="">All priorities</option>
                      {(prioMeta?.categories || []).map((c) => (
                        <option key={c.key} value={c.key}>{c.label} ({c.count})</option>
                      ))}
                    </select>
                  </div>
                  <div className="lg:col-span-1 flex items-end">
                    <button
                      onClick={clearFilters}
                      className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                      title="Clear search and filters"
                    >
                      Clear
                    </button>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-4">
                  <label className="inline-flex items-center gap-2 text-xs text-slate-600">
                    <input
                      type="checkbox"
                      checked={!!assignedBdm}
                      disabled={!selectedBdm && !assignedBdm}
                      onChange={(e) => { setAssignedBdm(e.target.checked ? selectedBdm : ''); setPage(0); }}
                    />
                    Assigned to selected BDM ({selectedBdm || 'none selected'})
                  </label>
                  {assignedBdm && assignedBdm !== selectedBdm ? (
                    <span className="inline-flex items-center gap-2 rounded-md border border-brand-200 bg-brand-50 px-2.5 py-1 text-xs text-brand-900">
                      Responsible BDM filter: <span className="font-semibold">{assignedBdm}</span>
                      <button onClick={() => { setAssignedBdm(''); setPage(0); }} className="font-semibold text-brand-700 hover:text-brand-900" title="Clear responsible BDM filter">×</button>
                    </span>
                  ) : null}
                </div>
                {prioMeta ? (
                  <div className="mt-3 text-xs text-slate-500">
                    Billing priority (recent: {prioMeta.recent_months.join(', ')}):{' '}
                    <span className="font-medium text-rose-700">Declining {prioMeta.counts.declining}</span> •{' '}
                    <span className="font-medium text-amber-700">Inactive {prioMeta.counts.inactive}</span> •{' '}
                    Never billed {prioMeta.counts.never_billed} • Active {prioMeta.counts.active}.
                    {prioMeta.insufficient_trend_data_count > 0 ? ` Trend not assessed for ${prioMeta.insufficient_trend_data_count} outlets due to limited positive months.` : null}
                  </div>
                ) : null}
                {filtersError ? (
                  <div className="mt-3 text-xs text-amber-700">Filter list could not be fully loaded: {filtersError}</div>
                ) : null}
              </div>

              <div className="p-0">
                {listError ? (
                  <div className="p-4">
                    <ErrorBlock title="Could not load outlets" message={listError} onRetry={loadOutlets} />
                  </div>
                ) : listLoading ? (
                  <div className="p-4"><LoadingBlock label="Loading outlets..." /></div>
                ) : outlets.length === 0 ? (
                  <div className="p-4">
                    <EmptyState title="No outlets found" message="Try a different search term or clear filters." />
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-sm">
                      <thead className="bg-slate-50">
                        <tr>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Code</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Outlet name</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Type</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Town</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Responsible BDM</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Owner</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Status</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Priority</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {outlets.map((o) => {
                          const selected = selectedCode === o.outlet_code;
                          return (
                            <tr
                              key={o.outlet_code}
                              onClick={() => onSelectOutlet(o.outlet_code)}
                              className={`cursor-pointer ${selected ? 'bg-brand-50' : 'hover:bg-slate-50'}`}
                            >
                              <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-700">{o.outlet_code}</td>
                              <td className="px-4 py-3 text-slate-900">
                                <div className="font-medium">{displayValue(o.outlet_name, '(No name recorded)')}</div>
                              </td>
                              <td className="whitespace-nowrap px-4 py-3 text-slate-700">{displayValue(o.outlet_type)}</td>
                              <td className="whitespace-nowrap px-4 py-3 text-slate-700">{displayValue(o.town_canonical || o.town_raw)}</td>
                              <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                                <div className="text-xs font-medium text-slate-800">{displayValue(o.assigned_bdm_name)}</div>
                                {o.assigned_bdm_code ? <div className="font-mono text-xs text-slate-500">{o.assigned_bdm_code}</div> : null}
                              </td>
                              <td className="px-4 py-3 text-slate-700">{displayValue(o.owner_name)}</td>
                              <td className="whitespace-nowrap px-4 py-3"><Badge statusRaw={o.status_raw} /></td>
                              <td className="whitespace-nowrap px-4 py-3"><PriorityBadge p={o.priority} /></td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-3">
                <div className="text-sm text-slate-600">
                  Showing <span className="font-medium text-slate-800">{showingFrom}</span>–<span className="font-medium text-slate-800">{showingTo}</span> of <span className="font-medium text-slate-800">{total}</span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    disabled={page === 0 || listLoading}
                    className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <span className="min-w-[90px] text-center text-sm text-slate-600">
                    Page {Math.min(page + 1, totalPages)} of {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                    disabled={page >= totalPages - 1 || listLoading}
                    className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          </section>

          {/* Right: details */}
          <section className="xl:col-span-5">
            {!selectedCode ? (
              <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-panel">
                <div className="max-w-md">
                  <h2 className="text-base font-semibold text-slate-900">Outlet details</h2>
                  <p className="mt-2 text-sm text-slate-600">
                    Select an outlet from the list to review outlet information, monthly billing history, and historical visits.
                  </p>
                  <div className="mt-6 rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
                    <div className="font-medium text-slate-800">What this view is for</div>
                    <ul className="mt-2 list-disc space-y-1 pl-5">
                      <li>Check outlet profile before a visit.</li>
                      <li>See whether billing records exist and how they changed by month.</li>
                      <li>Review previous visit notes and missing information.</li>
                    </ul>
                  </div>
                </div>
              </div>
            ) : detailLoading ? (
              <LoadingBlock label="Loading outlet details..." />
            ) : detailError ? (
              <ErrorBlock title="Could not load outlet details" message={detailError} onRetry={() => setSelectedCode((c) => c)} />
            ) : detail ? (
              <div className="space-y-5">
                <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
                  <div className="border-b border-slate-200 px-5 py-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <h2 className="text-lg font-semibold text-slate-900">
                            {displayValue(detail.outlet_name, '(No name recorded)')}
                          </h2>
                          <Badge statusRaw={detail.status_raw} />
                          <PriorityBadge p={detail.prioritisation} />
                        </div>
                        <p className="mt-1 text-sm text-slate-500">
                          <span className="font-mono">{detail.outlet_code}</span>
                          <span className="mx-2 text-slate-300">•</span>
                          {displayValue(detail.outlet_type)}
                          <span className="mx-2 text-slate-300">•</span>
                          {displayValue(detail.town_canonical || detail.town_raw)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {activeVisit && activeVisit.status === 'in_progress' ? (
                          <span className="inline-flex items-center rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800">
                            Visit in progress
                          </span>
                        ) : null}
                        <button
                          onClick={openStartVisit}
                          className="rounded-md bg-brand-700 px-3 py-2 text-sm font-medium text-white hover:bg-brand-900"
                        >
                          {activeVisit && activeVisit.status === 'in_progress' ? 'Continue visit' : 'Start visit'}
                        </button>
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 px-5 py-4 sm:grid-cols-2">
                    <Field label="Owner" value={displayValue(detail.owner_name)} />
                    <Field label="Phone" value={displayValue(detail.phone_raw)} />
                    <Field label="Credit days (original value)" value={displayCreditDays(detail.credit_days_raw)} />
                    <Field label="Onboarded" value={formatDate(detail.onboarded_date, detail.onboarded_raw)} />
                    <Field label="Town" value={displayValue(detail.town_canonical || detail.town_raw)} />
                    <Field label="Outlet type" value={displayValue(detail.outlet_type)} />
                    <Field
                      label="Coordinates"
                      value={
                        detail.latitude != null && detail.longitude != null
                          ? `${detail.latitude}, ${detail.longitude}`
                          : (detail.latitude_raw || detail.longitude_raw ? `${displayValue(detail.latitude_raw)} , ${displayValue(detail.longitude_raw)}` : 'Not recorded')
                      }
                    />
                    <Field
                      label="Visit / billing summary"
                      value={`${detail.summary?.visit_record_count ?? 0} visit(s) • ${detail.summary?.billing_record_count ?? 0} billing record(s)`}
                    />
                  </div>
                  <div className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
                    Credit days are shown exactly as recorded. No BDM assignment is inferred from town.
                  </div>
                </div>

                {/* Billing-based prioritisation context */}
                {detail.prioritisation ? (
                  <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-semibold text-slate-900">Billing priority</h3>
                        <PriorityBadge p={detail.prioritisation} />
                      </div>
                      <div className="text-xs text-slate-500">
                        {prioMeta?.recent_months ? `Recent window: ${prioMeta.recent_months.join(', ')}` : ''}
                      </div>
                    </div>
                    <div className="space-y-2 px-5 py-3 text-sm text-slate-700">
                      <div>{detail.prioritisation.reason}</div>
                      <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-600">
                        <span>Last positive billing: <span className="font-medium text-slate-800">{displayValue(detail.prioritisation.last_positive_month)}</span></span>
                        <span>Recent units: <span className="font-medium text-slate-800">{formatNumber(detail.prioritisation.recent_units)}</span></span>
                        <span>Recent value: <span className="font-medium text-slate-800">{formatCurrency(detail.prioritisation.recent_value)}</span></span>
                        {detail.prioritisation.units_change_pct != null ? (
                          <span>Units trend: <span className="font-medium text-slate-800">{detail.prioritisation.units_change_pct > 0 ? '+' : ''}{detail.prioritisation.units_change_pct}%</span></span>
                        ) : null}
                        {detail.prioritisation.value_change_pct != null ? (
                          <span>Value trend: <span className="font-medium text-slate-800">{detail.prioritisation.value_change_pct > 0 ? '+' : ''}{detail.prioritisation.value_change_pct}%</span></span>
                        ) : null}
                      </div>
                      {detail.prioritisation.trend_status === 'insufficient_data' ? (
                        <div className="text-xs text-amber-700">Trend comparison not assessed: fewer than 4 positive billing months available.</div>
                      ) : null}
                    </div>
                  </div>
                ) : null}

                {/* Visit recording */}
                {visitPanelOpen ? (
                  <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
                    <div className="border-b border-slate-200 px-5 py-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <h3 className="text-base font-semibold text-slate-900">Record field visit</h3>
                          <p className="mt-1 text-sm text-slate-500">
                            BDM-submitted visit record. This is not independently verified.
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          {activeVisit ? (
                            <span className={`inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium ${activeVisit.status === 'completed' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-amber-200 bg-amber-50 text-amber-800'}`}>
                              {activeVisit.status === 'completed' ? 'Completed' : 'In progress'}
                            </span>
                          ) : (
                            <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600">Not started</span>
                          )}
                          <button onClick={() => setVisitPanelOpen(false)} className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">Close</button>
                        </div>
                      </div>
                    </div>

                    <div className="space-y-5 px-5 py-4">
                      {visitMsg ? (
                        <div className={`rounded-md border px-3 py-2 text-sm ${visitMsg.type === 'error' ? 'border-rose-200 bg-rose-50 text-rose-800' : visitMsg.type === 'success' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-slate-200 bg-slate-50 text-slate-700'}`}>
                          <div>{visitMsg.text}</div>
                          {Array.isArray(visitMsg.errors) && visitMsg.errors.length > 0 ? (
                            <ul className="mt-2 list-disc space-y-1 pl-5">
                              {visitMsg.errors.map((er, i) => <li key={i}>{er}</li>)}
                            </ul>
                          ) : null}
                        </div>
                      ) : null}

                      {!activeVisit ? (
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                          <div className="sm:col-span-2">
                            <label className="mb-1 block text-xs font-medium text-slate-600">BDM (who is visiting)</label>
                            <select
                              value={selectedBdm}
                              onChange={(e) => setSelectedBdm(e.target.value)}
                              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                              disabled={bdmsLoading || visitBusy}
                            >
                              <option value="">{bdmsLoading ? 'Loading BDMs...' : 'Select BDM'}</option>
                              {bdms.map((b) => (
                                <option key={b.bdm_code} value={b.bdm_code}>{b.bdm_code} — {b.name} ({b.territory})</option>
                              ))}
                            </select>
                            <p className="mt-1 text-xs text-slate-500">BDM is selected manually. Outlet is not auto-assigned by territory.</p>
                          </div>
                          <div className="flex items-end">
                            <button
                              onClick={handleStartVisit}
                              disabled={visitBusy || bdmsLoading}
                              className="w-full rounded-md bg-brand-700 px-3 py-2 text-sm font-medium text-white hover:bg-brand-900 disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {visitBusy ? 'Starting...' : 'Start visit (record check-in)'}
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
                          <div className="grid grid-cols-1 gap-3 rounded-lg bg-slate-50 p-3 text-sm sm:grid-cols-2">
                            <div><span className="text-slate-500">BDM:</span> <span className="font-medium text-slate-800">{activeVisit.bdm_name || activeVisit.bdm_name_resolved}</span> <span className="font-mono text-xs text-slate-500">({activeVisit.bdm_code})</span></div>
                            <div><span className="text-slate-500">Check-in (UTC):</span> <span className="font-medium text-slate-800">{formatDateTime(activeVisit.check_in_at)}</span></div>
                            <div><span className="text-slate-500">Check-out (UTC):</span> <span className="font-medium text-slate-800">{activeVisit.check_out_at ? formatDateTime(activeVisit.check_out_at) : '—'}</span></div>
                            <div><span className="text-slate-500">Duration:</span> <span className="font-medium text-slate-800">{activeVisit.duration_minutes != null ? `${activeVisit.duration_minutes} min` : 'Calculated on completion'}</span></div>
                          </div>

                          {visitForm ? (
                            <>
                              <div>
                                <div className="flex items-center justify-between gap-2">
                                  <h4 className="text-sm font-semibold text-slate-900">Checklist (max 5)</h4>
                                  <span className="text-xs text-slate-500">Outlet type: {displayValue(activeVisit.outlet_type)}</span>
                                </div>
                                <div className="mt-3 space-y-3">
                                  {visitForm.checklist.map((item, idx) => (
                                    <div key={item.item_key} className="rounded-md border border-slate-200 p-3">
                                      <div className="flex items-start justify-between gap-3">
                                        <div className="text-sm text-slate-800"><span className="mr-2 text-slate-400">{idx + 1}.</span>{item.question}</div>
                                      </div>
                                      <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
                                        <div>
                                          <label className="mb-1 block text-xs text-slate-500">Status</label>
                                          <select
                                            value={item.response}
                                            disabled={visitBusy || activeVisit.status === 'completed'}
                                            onChange={(e) => updateChecklistItem(item.item_key, { response: e.target.value })}
                                            className="w-full rounded-md border border-slate-300 bg-white px-2 py-2 text-sm"
                                          >
                                            <option value="completed">Completed</option>
                                            <option value="not_completed">Not completed</option>
                                            <option value="not_applicable">Not applicable</option>
                                          </select>
                                        </div>
                                        <div className="sm:col-span-2">
                                          <label className="mb-1 block text-xs text-slate-500">Note (optional)</label>
                                          <input
                                            type="text"
                                            value={item.note}
                                            disabled={visitBusy || activeVisit.status === 'completed'}
                                            onChange={(e) => updateChecklistItem(item.item_key, { note: e.target.value })}
                                            placeholder="Short note if needed"
                                            className="w-full rounded-md border border-slate-300 bg-white px-2 py-2 text-sm"
                                          />
                                        </div>
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              </div>

                              <div>
                                <h4 className="text-sm font-semibold text-slate-900">Conversation & outcomes</h4>
                                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                                  <div className="sm:col-span-2">
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Main issue / concern discussed <span className="text-rose-600">*</span></label>
                                    <textarea value={visitForm.main_issue} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('main_issue', e.target.value)} rows={2} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="What was discussed?" />
                                  </div>
                                  <div className="sm:col-span-2">
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Agreed action / support required <span className="text-rose-600">*</span></label>
                                    <textarea value={visitForm.agreed_action} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('agreed_action', e.target.value)} rows={2} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="What was agreed?" />
                                  </div>
                                  <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Payment collected (optional)</label>
                                    <input type="number" min="0" step="0.01" value={visitForm.payment_collected} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('payment_collected', e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="Amount" />
                                  </div>
                                  <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Follow-up date (optional)</label>
                                    <input type="date" value={visitForm.follow_up_date || ''} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('follow_up_date', e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
                                  </div>
                                  <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Next order units (optional)</label>
                                    <input type="number" min="0" step="1" value={visitForm.next_order_units} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('next_order_units', e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="Units" />
                                  </div>
                                  <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Next order value (optional)</label>
                                    <input type="number" min="0" step="0.01" value={visitForm.next_order_value} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('next_order_value', e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="Value" />
                                  </div>
                                  <div className="sm:col-span-2">
                                    <label className="mb-1 block text-xs font-medium text-slate-600">Additional remarks (optional)</label>
                                    <textarea value={visitForm.remarks} disabled={visitBusy || activeVisit.status === 'completed'} onChange={(e) => updateVisitField('remarks', e.target.value)} rows={2} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="Any other note" />
                                  </div>
                                </div>
                                <p className="mt-2 text-xs text-slate-500">* Required only when completing the visit. You can save progress before completion. Optional numeric/date fields may be left blank.</p>
                              </div>

                              <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 pt-3">
                                <button onClick={handleSaveProgress} disabled={visitBusy || activeVisit.status === 'completed'} className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60">{visitBusy ? 'Saving...' : 'Save progress'}</button>
                                <button onClick={handleCompleteVisit} disabled={visitBusy || activeVisit.status === 'completed'} className="rounded-md bg-emerald-600 px-3 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60">{visitBusy ? 'Please wait...' : 'Complete visit'}</button>
                                {activeVisit.status === 'completed' ? <span className="text-sm text-emerald-700">This visit is completed and locked.</span> : <span className="text-xs text-slate-500">Completion records checkout time and duration on the server.</span>}
                              </div>
                            </>
                          ) : null}
                        </>
                      )}
                    </div>
                  </div>
                ) : null}

                {/* Billing */}
                <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
                  <div className="border-b border-slate-200 px-5 py-4">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <h3 className="text-base font-semibold text-slate-900">Monthly billing history</h3>
                        <p className="mt-1 text-sm text-slate-500">Records imported from monthly billing data.</p>
                      </div>
                      <div className="text-sm text-slate-500">{billing?.count ?? 0} record(s)</div>
                    </div>
                  </div>
                  <div className="p-4">
                    {!billing || billing.count === 0 ? (
                      <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-5 text-sm text-slate-700">
                        <div className="font-medium text-slate-900">No billing records available</div>
                        <p className="mt-1 text-slate-600">
                          This outlet has no monthly billing records in the imported dataset. This does not indicate zero sales.
                        </p>
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="min-w-full divide-y divide-slate-200 text-sm">
                          <thead className="bg-slate-50">
                            <tr>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Month</th>
                              <th className="px-3 py-2 text-right text-xs font-semibold uppercase tracking-wide text-slate-600">Units</th>
                              <th className="px-3 py-2 text-right text-xs font-semibold uppercase tracking-wide text-slate-600">Value</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {billing.items.map((r) => (
                              <tr key={r.id || `${r.outlet_code}-${r.month}`}>
                                <td className="px-3 py-2 font-medium text-slate-800">{displayValue(r.month || r.month_raw)}</td>
                                <td className="px-3 py-2 text-right text-slate-700">{formatNumber(r.units ?? r.units_raw)}</td>
                                <td className="px-3 py-2 text-right text-slate-700">{formatCurrency(r.value ?? r.value_raw)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </div>

                {/* New field visits */}
                <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
                  <div className="border-b border-slate-200 px-5 py-4">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <h3 className="text-base font-semibold text-slate-900">Newly recorded field visits</h3>
                        <p className="mt-1 text-sm text-slate-500">BDM-submitted visits recorded in this app (separate from imported history).</p>
                      </div>
                      <div className="text-sm text-slate-500">{fieldVisits?.count ?? 0} record(s)</div>
                    </div>
                  </div>
                  <div className="p-4">
                    {fieldVisits?.error ? (
                      <div className="mb-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">Could not load field visits: {fieldVisits.error}</div>
                    ) : null}
                    {!fieldVisits || fieldVisits.count === 0 ? (
                      <EmptyState title="No field visits recorded yet" message="Start a visit to create the first BDM-submitted record for this outlet." />
                    ) : (
                      <div className="space-y-3">
                        {fieldVisits.items.map((fv) => (
                          <div key={fv.id} className="rounded-lg border border-slate-200 p-3">
                            <div className="flex flex-wrap items-start justify-between gap-3">
                              <div>
                                <div className="flex items-center gap-2">
                                  <span className="font-medium text-slate-900">{displayValue(fv.bdm_name)}</span>
                                  <span className="font-mono text-xs text-slate-500">{fv.bdm_code}</span>
                                  <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${fv.status === 'completed' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-amber-200 bg-amber-50 text-amber-800'}`}>
                                    {fv.status === 'completed' ? 'Completed' : 'In progress'}
                                  </span>
                                </div>
                                <div className="mt-1 text-xs text-slate-500">
                                  Check-in: {formatDateTime(fv.check_in_at)}{fv.check_out_at ? ` • Check-out: ${formatDateTime(fv.check_out_at)}` : ''}{fv.duration_minutes != null ? ` • ${fv.duration_minutes} min` : ''}
                                </div>
                              </div>
                              {fv.status === 'in_progress' ? (
                                <button
                                  onClick={async () => {
                                    setVisitMsg(null);
                                    try {
                                      setVisitBusy(true);
                                      const full = await getFieldVisit(fv.id);
                                      await ensureBdmsLoaded();
                                      setSelectedBdm(full.bdm_code);
                                      setActiveVisit(full);
                                      setVisitForm(makeVisitForm(full));
                                      setVisitPanelOpen(true);
                                    } catch (e) {
                                      setVisitMsg({ type: 'error', text: e.message || 'Failed to open visit' });
                                      setVisitPanelOpen(true);
                                    } finally {
                                      setVisitBusy(false);
                                    }
                                  }}
                                  className="rounded-md border border-brand-600 px-3 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-50"
                                >
                                  Continue
                                </button>
                              ) : null}
                            </div>
                            <div className="mt-3 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
                              <div><span className="text-slate-500">Main issue:</span> <span className="text-slate-800">{displayValue(fv.main_issue)}</span></div>
                              <div><span className="text-slate-500">Agreed action:</span> <span className="text-slate-800">{displayValue(fv.agreed_action)}</span></div>
                              <div><span className="text-slate-500">Payment collected:</span> <span className="text-slate-800">{fv.payment_collected == null ? '—' : formatCurrency(fv.payment_collected)}</span></div>
                              <div><span className="text-slate-500">Next order:</span> <span className="text-slate-800">{fv.next_order_units == null && fv.next_order_value == null ? '—' : `${fv.next_order_units ?? '—'} units / ${fv.next_order_value == null ? '—' : formatCurrency(fv.next_order_value)}`}</span></div>
                              <div><span className="text-slate-500">Follow-up date:</span> <span className="text-slate-800">{displayValue(fv.follow_up_date)}</span></div>
                              <div><span className="text-slate-500">Remarks:</span> <span className="text-slate-800">{displayValue(fv.remarks)}</span></div>
                            </div>
                            {Array.isArray(fv.checklist) && fv.checklist.length > 0 ? (
                              <div className="mt-3 border-t border-slate-100 pt-2">
                                <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Checklist</div>
                                <ul className="mt-2 space-y-1 text-sm text-slate-700">
                                  {fv.checklist.map((c) => (
                                    <li key={c.item_key} className="flex flex-wrap gap-x-2">
                                      <span className={c.response === 'completed' ? 'text-emerald-700' : c.response === 'not_completed' ? 'text-amber-700' : 'text-slate-500'}>
                                        [{c.response === 'completed' ? 'Done' : c.response === 'not_completed' ? 'Not done' : 'N/A'}]
                                      </span>
                                      <span>{c.question}</span>
                                      {c.note ? <span className="text-slate-500">— {c.note}</span> : null}
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {/* Visits */}
                <div className="rounded-xl border border-slate-200 bg-white shadow-panel">
                  <div className="border-b border-slate-200 px-5 py-4">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <h3 className="text-base font-semibold text-slate-900">Historical visits</h3>
                        <p className="mt-1 text-sm text-slate-500">Previous visit records for this outlet.</p>
                      </div>
                      <div className="text-sm text-slate-500">{visits?.count ?? 0} record(s)</div>
                    </div>
                  </div>
                  <div className="p-4">
                    {!visits || visits.count === 0 ? (
                      <EmptyState title="No visit records found" message="This outlet has no historical visits in the imported dataset." />
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="min-w-full divide-y divide-slate-200 text-sm">
                          <thead className="bg-slate-50">
                            <tr>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Date</th>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">BDM</th>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Check-in</th>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Duration</th>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Purpose</th>
                              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Remarks</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 align-top">
                            {visits.items.map((v) => (
                              <tr key={v.visit_id}>
                                <td className="whitespace-nowrap px-3 py-2 text-slate-800">
                                  <div className="font-medium">{formatDate(v.visit_date, v.visit_date_raw)}</div>
                                  <div className="mt-0.5 font-mono text-[11px] text-slate-400">{v.visit_id}</div>
                                </td>
                                <td className="px-3 py-2 text-slate-700">
                                  <div>{displayValue(v.bdm_name_raw)}</div>
                                  <div className="mt-0.5 font-mono text-[11px] text-slate-400">{displayValue(v.bdm_code)}</div>
                                </td>
                                <td className="whitespace-nowrap px-3 py-2 text-slate-700">{displayValue(v.check_in_time || v.check_in_raw)}</td>
                                <td className="whitespace-nowrap px-3 py-2 text-slate-700">{formatDuration(v.duration_mins, v.duration_raw)}</td>
                                <td className="px-3 py-2 text-slate-700">{displayValue(v.purpose_raw || v.purpose_normalized)}</td>
                                <td className="min-w-[180px] px-3 py-2 text-slate-700">{displayValue(v.remarks, 'No remarks')}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ) : null}
          </section>
        </div>
        ) : null}
      </main>
    </div>
  );
}
