const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      headers: { 'Accept': 'application/json', ...(options.headers || {}) },
      ...options,
    });
  } catch (e) {
    if (e instanceof TypeError) {
      throw new Error('Cannot reach the backend server. Check that the API is running and try again.');
    }
    throw e;
  }
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const message = (data && data.detail) || `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export function getHealth() {
  return request('/health');
}

export function getOutletFilters() {
  return request('/outlets-meta/filters');
}

export function getPrioritisationMeta() {
  return request('/outlets-meta/prioritisation');
}

export function getOutlets({ q, town, outletType, status, priority, assignedBdm, limit = 25, offset = 0 } = {}) {
  const params = new URLSearchParams();
  if (q && q.trim()) params.set('q', q.trim());
  if (town) params.set('town', town);
  if (outletType) params.set('outlet_type', outletType);
  if (status) params.set('status', status);
  if (priority) params.set('priority', priority);
  if (assignedBdm) params.set('assigned_bdm', assignedBdm);
  params.set('limit', String(limit));
  params.set('offset', String(offset));
  return request(`/outlets?${params.toString()}`);
}

export function getDashboard(bdmCode) {
  return request(`/dashboard?bdm_code=${encodeURIComponent(bdmCode)}`);
}

export function getManagementOverview() {
  return request('/management/overview');
}

export function getOutlet(code) {
  return request(`/outlets/${encodeURIComponent(code)}`);
}

export function getOutletBilling(code) {
  return request(`/outlets/${encodeURIComponent(code)}/billing`);
}

export function getOutletVisits(code) {
  return request(`/outlets/${encodeURIComponent(code)}/visits`);
}

export function getBdms() {
  return request('/bdms');
}

export function startFieldVisit({ outlet_code, bdm_code }) {
  return request('/field-visits', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ outlet_code, bdm_code }),
  });
}

export function getFieldVisit(id) {
  return request(`/field-visits/${encodeURIComponent(id)}`);
}

export function saveFieldVisit(id, payload) {
  return request(`/field-visits/${encodeURIComponent(id)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function completeFieldVisit(id, payload) {
  return request(`/field-visits/${encodeURIComponent(id)}/complete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function getOutletFieldVisits(code) {
  return request(`/outlets/${encodeURIComponent(code)}/field-visits`);
}

export { API_BASE };
