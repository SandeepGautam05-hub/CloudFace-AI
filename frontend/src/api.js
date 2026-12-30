const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export function resolveUrl(path) {
  if (!path) return '';
  if (/^https?:\/\//i.test(path) || path.startsWith('data:')) return path;
  return `${API_BASE}${path}`;
}

export function getToken() {
  return localStorage.getItem('cloudface_token') || '';
}

export function setToken(token) {
  if (token) {
    localStorage.setItem('cloudface_token', token);
  } else {
    localStorage.removeItem('cloudface_token');
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return null;
  }

  let data = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    const err = new Error(data?.detail || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  // Health
  health: () => request('/api/health'),

  // Auth
  register: (payload) =>
    request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (payload) =>
    request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  me: () => request('/api/auth/me'),

  // Collections
  listCollections: () => request('/api/collections'),
  getCollection: (id) => request(`/api/collections/${id}`),
  createCollection: (payload) =>
    request('/api/collections', { method: 'POST', body: JSON.stringify(payload) }),
  updateCollection: (id, payload) =>
    request(`/api/collections/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteCollection: (id) => request(`/api/collections/${id}`, { method: 'DELETE' }),
  listMembers: (collectionId) => request(`/api/collections/${collectionId}/members`),
  addMember: (collectionId, payload) =>
    request(`/api/collections/${collectionId}/members`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  removeMember: (collectionId, userId) =>
    request(`/api/collections/${collectionId}/members/${userId}`, { method: 'DELETE' }),

  // Images
  listCollectionImages: (collectionId) => request(`/api/collections/${collectionId}/images`),
  getImage: (imageId) => request(`/api/images/${imageId}`),
  uploadImage: (file, collectionId, accessPolicy = 'inherit') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('collection_id', collectionId);
    fd.append('access_policy', accessPolicy);
    return request('/api/images/upload', { method: 'POST', body: fd });
  },
  retryImage: (imageId) => request(`/api/images/${imageId}/retry`, { method: 'POST' }),
  deleteImage: (imageId) => request(`/api/images/${imageId}`, { method: 'DELETE' }),

  // Face Search
  detectReferenceFaces: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request('/api/search-face/detect', { method: 'POST', body: fd });
  },
  searchFace: ({ file, collectionIds, threshold, selectedFaceIndex, consentConfirmed }) => {
    const fd = new FormData();
    fd.append('file', file);
    if (collectionIds && collectionIds.length > 0) {
      fd.append('collection_ids', collectionIds.join(','));
    }
    fd.append('threshold', String(threshold));
    fd.append('selected_face_index', String(selectedFaceIndex || 0));
    fd.append('consent_confirmed', String(Boolean(consentConfirmed)));
    return request('/api/search-face', { method: 'POST', body: fd });
  },
  getSearchStatus: (requestId) => request(`/api/search/status/${requestId}`),

  // Admin
  adminStats: () => request('/api/admin/stats'),
  adminJobs: (status = 'all') => request(`/api/admin/jobs?status=${encodeURIComponent(status)}`),
  adminReindex: (onlyFailed = true) =>
    request(`/api/admin/reindex?only_failed=${onlyFailed}`, { method: 'POST' }),
  adminUsers: () => request('/api/admin/users'),
  adminUpdateUser: (userId, payload) =>
    request(`/api/admin/users/${userId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  adminAuditLogs: () => request('/api/admin/audit-logs'),
};
