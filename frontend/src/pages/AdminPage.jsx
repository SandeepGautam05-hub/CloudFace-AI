import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  FolderPlus,
  Globe,
  HardDrive,
  Images,
  Loader2,
  Lock,
  RefreshCw,
  ScrollText,
  Shield,
  Trash2,
  Upload,
  UserPlus,
  Users,
  XCircle,
} from 'lucide-react';
import { api, resolveUrl } from '../api';

export default function AdminPage({ onCollectionsChanged }) {
  const [tab, setTab] = useState('upload'); // upload | collections | jobs | users | audit
  const [stats, setStats] = useState(null);
  const [collections, setCollections] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [jobFilter, setJobFilter] = useState('all');
  const [users, setUsers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [banner, setBanner] = useState({ type: '', text: '' });

  // Upload state
  const [targetCollectionId, setTargetCollectionId] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState({ done: 0, total: 0 });
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef(null);

  // Create collection form
  const [newColName, setNewColName] = useState('');
  const [newColDesc, setNewColDesc] = useState('');
  const [newColDate, setNewColDate] = useState('');
  const [newColVis, setNewColVis] = useState('public');

  // Collection members panel
  const [activeMemberColId, setActiveMemberColId] = useState(null);
  const [members, setMembers] = useState([]);
  const [memberEmail, setMemberEmail] = useState('');
  const [memberCanDownload, setMemberCanDownload] = useState(true);

  const flash = (type, text) => {
    setBanner({ type, text });
    setTimeout(() => setBanner((b) => (b.text === text ? { type: '', text: '' } : b)), 4500);
  };

  const loadCore = useCallback(async () => {
    try {
      const [st, cols] = await Promise.all([api.adminStats(), api.listCollections()]);
      setStats(st);
      setCollections(cols);
      setTargetCollectionId((prev) => prev || cols[0]?.collection_id || '');
    } catch (err) {
      flash('error', err.message || 'Failed to load admin overview.');
    }
  }, []);

  const loadJobs = useCallback(async () => {
    try {
      const list = await api.adminJobs(jobFilter);
      setJobs(list);
    } catch (err) {
      flash('error', err.message);
    }
  }, [jobFilter]);

  const loadUsers = useCallback(async () => {
    try {
      setUsers(await api.adminUsers());
    } catch (err) {
      flash('error', err.message);
    }
  }, []);

  const loadAudit = useCallback(async () => {
    try {
      setAuditLogs(await api.adminAuditLogs());
    } catch (err) {
      flash('error', err.message);
    }
  }, []);

  useEffect(() => {
    loadCore();
    loadJobs();
  }, [loadCore, loadJobs]);

  useEffect(() => {
    if (tab === 'jobs') loadJobs();
    if (tab === 'users') loadUsers();
    if (tab === 'audit') loadAudit();
  }, [tab, loadJobs, loadUsers, loadAudit]);

  // Auto-poll while any images are queued or processing
  useEffect(() => {
    const hasPending =
      (stats?.queued_images || 0) > 0 || (stats?.processing_images || 0) > 0;
    if (!hasPending) return;
    const timer = setInterval(() => {
      loadCore();
      loadJobs();
    }, 2200);
    return () => clearInterval(timer);
  }, [stats, loadCore, loadJobs]);

  const handleUploadFiles = async (fileList) => {
    const files = Array.from(fileList || []).filter((f) => f.type.startsWith('image/'));
    if (!files.length) {
      flash('error', 'No valid image files selected (JPEG, PNG, WebP).');
      return;
    }
    if (!targetCollectionId) {
      flash('error', 'Please create or select a target collection first.');
      return;
    }
    setUploading(true);
    setUploadProgress({ done: 0, total: files.length });
    let ok = 0;
    let fail = 0;
    for (let i = 0; i < files.length; i += 1) {
      try {
        await api.uploadImage(files[i], targetCollectionId);
        ok += 1;
      } catch {
        fail += 1;
      }
      setUploadProgress({ done: i + 1, total: files.length });
    }
    setUploading(false);
    flash(
      fail ? 'error' : 'success',
      `Uploaded ${ok} photo(s) for background face indexing${fail ? ` (${fail} failed)` : ''}.`
    );
    await loadCore();
    await loadJobs();
    onCollectionsChanged?.();
  };

  const handleCreateCollection = async (e) => {
    e.preventDefault();
    if (!newColName.trim()) return;
    try {
      await api.createCollection({
        collection_name: newColName.trim(),
        description: newColDesc.trim(),
        event_date: newColDate || null,
        visibility: newColVis,
      });
      setNewColName('');
      setNewColDesc('');
      setNewColDate('');
      setNewColVis('public');
      flash('success', 'Collection created successfully.');
      await loadCore();
      onCollectionsChanged?.();
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleDeleteCollection = async (col) => {
    if (
      !window.confirm(
        `Delete "${col.collection_name}" and all ${col.image_count} photos & face vectors inside it?`
      )
    )
      return;
    try {
      await api.deleteCollection(col.collection_id);
      flash('success', `Deleted collection "${col.collection_name}".`);
      if (activeMemberColId === col.collection_id) setActiveMemberColId(null);
      await loadCore();
      await loadJobs();
      onCollectionsChanged?.();
    } catch (err) {
      flash('error', err.message);
    }
  };

  const openMembers = async (colId) => {
    setActiveMemberColId(colId);
    try {
      setMembers(await api.listMembers(colId));
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleAddMember = async (e) => {
    e.preventDefault();
    if (!activeMemberColId || !memberEmail.trim()) return;
    try {
      await api.addMember(activeMemberColId, {
        email: memberEmail.trim(),
        can_download: memberCanDownload,
      });
      setMemberEmail('');
      setMembers(await api.listMembers(activeMemberColId));
      flash('success', 'Member access granted.');
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleRemoveMember = async (userId) => {
    try {
      await api.removeMember(activeMemberColId, userId);
      setMembers(await api.listMembers(activeMemberColId));
      flash('success', 'Member access revoked.');
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleDeleteImage = async (img) => {
    if (!window.confirm(`Delete "${img.original_filename}" and its face embeddings?`)) return;
    try {
      await api.deleteImage(img.image_id);
      flash('success', 'Image and embeddings deleted.');
      await loadCore();
      await loadJobs();
      onCollectionsChanged?.();
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleRetryImage = async (imageId) => {
    try {
      await api.retryImage(imageId);
      flash('success', 'Re-queued image for indexing.');
      await loadCore();
      await loadJobs();
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleReindexAllFailed = async () => {
    try {
      const res = await api.adminReindex(true);
      flash('success', `Re-queued ${res.queued} failed image(s).`);
      await loadCore();
      await loadJobs();
    } catch (err) {
      flash('error', err.message);
    }
  };

  const handleToggleRole = async (u) => {
    try {
      const nextRole = u.role === 'admin' ? 'user' : 'admin';
      await api.adminUpdateUser(u.user_id, {
        role: nextRole,
        authentication_status: u.authentication_status,
      });
      await loadUsers();
      flash('success', `Updated ${u.email} role to ${nextRole}.`);
    } catch (err) {
      flash('error', err.message);
    }
  };

  const statusBadge = (status) => {
    const map = {
      indexed: { cls: 'bg-emerald-50 text-emerald-700 border-emerald-200', icon: CheckCircle2 },
      processing: { cls: 'bg-blue-50 text-blue-700 border-blue-200', icon: Loader2 },
      queued: { cls: 'bg-amber-50 text-amber-700 border-amber-200', icon: Clock },
      failed: { cls: 'bg-red-50 text-red-700 border-red-200', icon: XCircle },
    };
    const cfg = map[status] || map.queued;
    const Icon = cfg.icon;
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold capitalize ${cfg.cls}`}
      >
        <Icon className={`h-3 w-3 ${status === 'processing' ? 'animate-spin' : ''}`} />
        {status}
      </span>
    );
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Admin Console
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage cloud collections, upload photographs, monitor ArcFace indexing, and audit access.
          </p>
        </div>

        <button
          onClick={() => {
            loadCore();
            loadJobs();
          }}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Status
        </button>
      </div>

      {/* Feedback Banner */}
      {banner.text && (
        <div
          className={`mt-5 flex items-center gap-2 rounded-xl border px-4 py-3 text-xs font-medium ${
            banner.type === 'error'
              ? 'border-red-200 bg-red-50 text-red-700'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
        >
          {banner.type === 'error' ? (
            <AlertCircle className="h-4 w-4 shrink-0" />
          ) : (
            <CheckCircle2 className="h-4 w-4 shrink-0" />
          )}
          {banner.text}
        </div>
      )}

      {/* Stats Grid */}
      {stats && (
        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            { label: 'Collections', value: stats.total_collections, sub: `${stats.total_users} users` },
            { label: 'Indexed Photos', value: stats.indexed_images, sub: `${stats.total_images} total` },
            { label: 'Indexed Faces', value: stats.total_faces, sub: `${stats.total_vectors} vectors` },
            {
              label: 'Queue / Failed',
              value: `${stats.queued_images + stats.processing_images} / ${stats.failed_images}`,
              sub: stats.avg_indexing_ms ? `Avg ${stats.avg_indexing_ms} ms` : 'Idle',
            },
            {
              label: 'Infrastructure',
              value: stats.database_backend.toUpperCase(),
              sub: `${stats.vector_backend} · ${stats.storage_backend}`,
            },
          ].map((kpi) => (
            <div
              key={kpi.label}
              className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                {kpi.label}
              </div>
              <div className="mt-1 text-xl font-extrabold text-slate-900">{kpi.value}</div>
              <div className="mt-0.5 truncate font-mono text-[10px] text-slate-500">
                {kpi.sub}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Tabs */}
      <div className="mt-6 flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
        {[
          { id: 'upload', label: 'Upload Photos', icon: Upload },
          { id: 'collections', label: 'Collections', icon: FolderPlus },
          { id: 'jobs', label: 'Indexing Queue', icon: Activity },
          { id: 'users', label: 'Users & Roles', icon: Users },
          { id: 'audit', label: 'Audit Logs', icon: ScrollText },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                tab === t.id
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB: Upload */}
      {tab === 'upload' && (
        <div className="mt-6 rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="w-full max-w-sm">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Destination Collection
              </label>
              <select
                value={targetCollectionId}
                onChange={(e) => setTargetCollectionId(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
              >
                {collections.map((c) => (
                  <option key={c.collection_id} value={c.collection_id}>
                    {c.collection_name} ({c.visibility})
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2 text-xs text-slate-500">
              <HardDrive className="h-4 w-4" />
              Automatic SCRFD + ArcFace background indexing upon upload
            </div>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              handleUploadFiles(e.dataTransfer.files);
            }}
            onClick={() => !uploading && fileInputRef.current?.click()}
            className={`mt-6 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-16 text-center transition ${
              dragActive
                ? 'border-indigo-500 bg-indigo-50/70'
                : 'border-slate-300 bg-slate-50/70 hover:border-indigo-400 hover:bg-indigo-50/30'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => handleUploadFiles(e.target.files)}
              className="hidden"
            />
            {uploading ? (
              <>
                <Loader2 className="h-10 w-10 animate-spin text-indigo-600" />
                <p className="mt-3 text-sm font-bold text-slate-900">
                  Uploading {uploadProgress.done} / {uploadProgress.total}...
                </p>
              </>
            ) : (
              <>
                <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-600">
                  <Upload className="h-7 w-7" />
                </div>
                <p className="mt-4 text-sm font-bold text-slate-900">
                  Drag & drop event photos here, or click to browse
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  JPEG, PNG, WebP · Multiple & group photos supported · Max 15 MB per file
                </p>
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB: Collections */}
      {tab === 'collections' && (
        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          <form
            onSubmit={handleCreateCollection}
            className="h-fit rounded-3xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-4"
          >
            <h2 className="text-sm font-bold text-slate-900">Create New Collection</h2>
            <div className="mt-4 space-y-3.5">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Name</label>
                <input
                  type="text"
                  required
                  value={newColName}
                  onChange={(e) => setNewColName(e.target.value)}
                  placeholder="e.g. Graduation Ceremony 2026"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Description
                </label>
                <textarea
                  rows={2}
                  value={newColDesc}
                  onChange={(e) => setNewColDesc(e.target.value)}
                  placeholder="Event summary..."
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Event Date
                  </label>
                  <input
                    type="date"
                    value={newColDate}
                    onChange={(e) => setNewColDate(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Visibility
                  </label>
                  <select
                    value={newColVis}
                    onChange={(e) => setNewColVis(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="public">Public</option>
                    <option value="restricted">Restricted</option>
                    <option value="private">Private</option>
                  </select>
                </div>
              </div>
              <button
                type="submit"
                className="w-full rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-bold text-white shadow-sm hover:bg-indigo-700"
              >
                Create Collection
              </button>
            </div>
          </form>

          <div className="space-y-4 lg:col-span-8">
            {collections.map((col) => (
              <div
                key={col.collection_id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-slate-900">{col.collection_name}</h3>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          col.visibility === 'public'
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-amber-50 text-amber-800'
                        }`}
                      >
                        {col.visibility === 'public' ? (
                          <Globe className="h-3 w-3" />
                        ) : (
                          <Lock className="h-3 w-3" />
                        )}
                        {col.visibility}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {col.description || 'No description provided.'}
                    </p>
                    <div className="mt-2 flex items-center gap-4 text-[11px] font-medium text-slate-600">
                      <span>{col.image_count} photos</span>
                      <span>{col.indexed_count} indexed</span>
                      <span>{col.face_count} faces</span>
                      {col.event_date && <span>Event: {col.event_date}</span>}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={() =>
                        activeMemberColId === col.collection_id
                          ? setActiveMemberColId(null)
                          : openMembers(col.collection_id)
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <UserPlus className="h-3.5 w-3.5" />
                      Permissions
                    </button>
                    <button
                      onClick={() => handleDeleteCollection(col)}
                      className="rounded-lg border border-red-200 p-1.5 text-red-600 hover:bg-red-50"
                      title="Delete collection"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                {/* Member Permissions Drawer */}
                {activeMemberColId === col.collection_id && (
                  <div className="mt-4 border-t border-slate-100 pt-4">
                    <div className="text-xs font-bold text-slate-800">
                      Authorized Members (for restricted/private albums)
                    </div>
                    <form onSubmit={handleAddMember} className="mt-2.5 flex flex-wrap gap-2">
                      <input
                        type="email"
                        required
                        value={memberEmail}
                        onChange={(e) => setMemberEmail(e.target.value)}
                        placeholder="user@cloudface.app"
                        className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                      />
                      <label className="flex items-center gap-1.5 text-xs text-slate-600">
                        <input
                          type="checkbox"
                          checked={memberCanDownload}
                          onChange={(e) => setMemberCanDownload(e.target.checked)}
                        />
                        Allow downloads
                      </label>
                      <button
                        type="submit"
                        className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                      >
                        Grant Access
                      </button>
                    </form>
                    <div className="mt-3 space-y-1.5">
                      {members.map((m) => (
                        <div
                          key={m.id}
                          className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs"
                        >
                          <div>
                            <span className="font-semibold text-slate-800">{m.email}</span>
                            <span className="ml-2 text-[10px] text-slate-500">
                              {m.can_download ? 'View + Download' : 'View only'}
                            </span>
                          </div>
                          <button
                            onClick={() => handleRemoveMember(m.user_id)}
                            className="text-xs font-medium text-red-600 hover:underline"
                          >
                            Revoke
                          </button>
                        </div>
                      ))}
                      {members.length === 0 && (
                        <div className="text-[11px] text-slate-400">
                          No explicit members granted yet.
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB: Jobs */}
      {tab === 'jobs' && (
        <div className="mt-6 rounded-3xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
            <div className="flex flex-wrap gap-1.5">
              {['all', 'indexed', 'queued', 'processing', 'failed'].map((s) => (
                <button
                  key={s}
                  onClick={() => setJobFilter(s)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold capitalize transition ${
                    jobFilter === s
                      ? 'bg-slate-900 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
            {(stats?.failed_images || 0) > 0 && (
              <button
                onClick={handleReindexAllFailed}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-bold text-white hover:bg-amber-600"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry Failed Jobs
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Photo</th>
                  <th className="px-4 py-3">Collection</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Faces</th>
                  <th className="px-4 py-3">Index Time</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.map((img) => (
                  <tr key={img.image_id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <img
                          src={resolveUrl(img.preview_url)}
                          alt={img.original_filename}
                          className="h-10 w-10 rounded-lg border border-slate-200 object-cover"
                        />
                        <div className="min-w-0">
                          <div className="max-w-[200px] truncate font-semibold text-slate-900">
                            {img.original_filename}
                          </div>
                          {img.error_message && (
                            <div className="max-w-[260px] truncate text-[10px] text-red-600">
                              {img.error_message}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{img.collection_name}</td>
                    <td className="px-4 py-3">{statusBadge(img.image_status)}</td>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-800">
                      {img.face_count}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-500">
                      {img.indexing_ms ? `${img.indexing_ms} ms` : '—'}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handleRetryImage(img.image_id)}
                          className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100"
                          title="Re-index image"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => handleDeleteImage(img)}
                          className="rounded-lg border border-red-200 p-1.5 text-red-600 hover:bg-red-50"
                          title="Delete image & vectors"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {jobs.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-5 py-12 text-center text-slate-400">
                      <Images className="mx-auto h-8 w-8 opacity-40" />
                      <div className="mt-2 text-xs">No photos in this view yet.</div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB: Users */}
      {tab === 'users' && (
        <div className="mt-6 overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3">User</th>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.user_id} className="hover:bg-slate-50/70">
                  <td className="px-5 py-3 font-semibold text-slate-900">{u.full_name}</td>
                  <td className="px-4 py-3 font-mono text-slate-600">{u.email}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                        u.role === 'admin'
                          ? 'bg-indigo-50 text-indigo-700'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      <Shield className="h-3 w-3" />
                      {u.role}
                    </span>
                  </td>
                  <td className="px-4 py-3 capitalize text-emerald-700">
                    {u.authentication_status}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => handleToggleRole(u)}
                      className="rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      Make {u.role === 'admin' ? 'User' : 'Admin'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* TAB: Audit Logs */}
      {tab === 'audit' && (
        <div className="mt-6 overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Timestamp</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((log) => (
                  <tr key={log.log_id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-[11px] text-slate-500">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                        {log.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{log.user_email || 'anonymous'}</td>
                    <td className="max-w-md truncate px-4 py-3 font-mono text-[10px] text-slate-500">
                      {log.details ? JSON.stringify(log.details) : '—'}
                    </td>
                  </tr>
                ))}
                {auditLogs.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-5 py-10 text-center text-xs text-slate-400">
                      No audit events logged yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
