import React from 'react';
import {
  ArrowRight,
  Camera,
  Cloud,
  Cpu,
  Database,
  Globe,
  Images,
  Lock,
  ScanFace,
  ShieldCheck,
  Sparkles,
  Upload,
  Users,
} from 'lucide-react';
import { resolveUrl } from '../api';

export default function HomePage({ collections, onStartCapture, onStartUpload, onSelectCollection }) {
  const totalPhotos = collections.reduce((s, c) => s + (c.indexed_count || 0), 0);
  const totalFaces = collections.reduce((s, c) => s + (c.face_count || 0), 0);

  return (
    <div className="bg-slate-50">
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-slate-200/80 bg-white bg-dot-grid">
        <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-indigo-100/60 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -left-24 h-96 w-96 rounded-full bg-blue-100/50 blur-3xl" />

        <div className="relative mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-24 lg:px-8">
          <div className="grid items-center gap-12 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <div className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                <Sparkles className="h-3.5 w-3.5" />
                InsightFace ArcFace + Qdrant Vector Search
              </div>

              <h1 className="mt-5 text-4xl font-extrabold tracking-tight text-slate-900 sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
                Capture a face.{' '}
                <span className="bg-gradient-to-r from-indigo-600 to-blue-600 bg-clip-text text-transparent">
                  Discover every photo
                </span>{' '}
                you appear in.
              </h1>

              <p className="mt-5 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg">
                AI-powered cloud photo retrieval for weddings, conferences, campus fests, and
                authorized event albums. Search thousands of indexed photographs in milliseconds
                using privacy-first facial embeddings — no manual tagging required.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <button
                  onClick={onStartCapture}
                  className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-indigo-200 transition hover:-translate-y-0.5 hover:bg-indigo-700"
                >
                  <Camera className="h-4 w-4" />
                  Capture Live Face
                  <ArrowRight className="h-4 w-4" />
                </button>
                <button
                  onClick={onStartUpload}
                  className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3.5 text-sm font-semibold text-slate-800 shadow-sm transition hover:border-slate-400 hover:bg-slate-50"
                >
                  <Upload className="h-4 w-4" />
                  Upload Reference Photo
                </button>
              </div>

              <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-slate-500">
                <span className="flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  Reference photos processed in memory only
                </span>
                <span className="flex items-center gap-1.5">
                  <Lock className="h-4 w-4 text-indigo-600" />
                  Short-lived signed preview URLs
                </span>
              </div>
            </div>

            {/* Visual Architecture Card */}
            <div className="lg:col-span-5">
              <div className="rounded-3xl border border-slate-200 bg-white/95 p-6 shadow-xl shadow-slate-200/70 backdrop-blur">
                <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                  <div className="flex items-center gap-2">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
                      <ScanFace className="h-4 w-4" />
                    </div>
                    <div>
                      <div className="text-xs font-bold text-slate-900">Live Index Snapshot</div>
                      <div className="text-[11px] text-slate-500">Authorized Cloud Collections</div>
                    </div>
                  </div>
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                    Active
                  </span>
                </div>

                <div className="mt-5 grid grid-cols-3 gap-3">
                  <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3.5 text-center">
                    <div className="text-2xl font-extrabold text-slate-900">
                      {collections.length}
                    </div>
                    <div className="mt-0.5 text-[11px] font-medium text-slate-500">Albums</div>
                  </div>
                  <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3.5 text-center">
                    <div className="text-2xl font-extrabold text-indigo-600">{totalPhotos}</div>
                    <div className="mt-0.5 text-[11px] font-medium text-slate-500">Photos</div>
                  </div>
                  <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3.5 text-center">
                    <div className="text-2xl font-extrabold text-blue-600">{totalFaces}</div>
                    <div className="mt-0.5 text-[11px] font-medium text-slate-500">Faces</div>
                  </div>
                </div>

                <div className="mt-5 space-y-2.5">
                  {[
                    { icon: Cpu, label: 'Detection & Alignment', val: 'SCRFD + 5-pt Landmark' },
                    { icon: ScanFace, label: 'Embedding Model', val: 'ArcFace 512-D Cosine' },
                    { icon: Database, label: 'Vector Search', val: 'Qdrant Filtered ANN' },
                    { icon: Cloud, label: 'Cloud Storage', val: 'Signed URLs / AWS S3' },
                  ].map(({ icon: Icon, label, val }) => (
                    <div
                      key={label}
                      className="flex items-center justify-between rounded-xl border border-slate-100 px-3.5 py-2.5 text-xs"
                    >
                      <span className="flex items-center gap-2 font-medium text-slate-600">
                        <Icon className="h-3.5 w-3.5 text-indigo-600" />
                        {label}
                      </span>
                      <span className="font-mono text-[11px] font-semibold text-slate-900">
                        {val}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Accessible Collections */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">
              Authorized Collections
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Select a specific album to narrow your face search, or search across all permitted collections.
            </p>
          </div>
          <button
            onClick={onStartCapture}
            className="text-sm font-semibold text-indigo-600 hover:text-indigo-700"
          >
            Search all collections →
          </button>
        </div>

        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {collections.map((col) => (
            <button
              key={col.collection_id}
              onClick={() => onSelectCollection(col.collection_id)}
              className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white text-left shadow-sm transition hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md"
            >
              <div className="relative h-40 w-full overflow-hidden bg-gradient-to-br from-slate-100 via-indigo-50 to-blue-50">
                {col.cover_url ? (
                  <img
                    src={resolveUrl(col.cover_url)}
                    alt={col.collection_name}
                    className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                  />
                ) : (
                  <div className="flex h-full w-full flex-col items-center justify-center text-slate-400">
                    <Images className="h-9 w-9 opacity-60" />
                    <span className="mt-1.5 text-[11px] font-medium">Ready for uploads</span>
                  </div>
                )}
                <div className="absolute right-3 top-3">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide backdrop-blur ${
                      col.visibility === 'public'
                        ? 'bg-white/90 text-emerald-700'
                        : 'bg-slate-900/80 text-amber-300'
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
              </div>

              <div className="flex flex-1 flex-col p-4">
                <h3 className="font-bold text-slate-900 group-hover:text-indigo-600">
                  {col.collection_name}
                </h3>
                <p className="mt-1 line-clamp-2 flex-1 text-xs leading-relaxed text-slate-500">
                  {col.description || 'Indexed event photography collection.'}
                </p>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
                  <div className="flex items-center gap-3">
                    <span className="flex items-center gap-1 font-medium">
                      <Images className="h-3.5 w-3.5 text-slate-400" />
                      {col.indexed_count}
                    </span>
                    <span className="flex items-center gap-1 font-medium">
                      <Users className="h-3.5 w-3.5 text-slate-400" />
                      {col.face_count}
                    </span>
                  </div>
                  <span className="text-[11px] font-semibold text-indigo-600">
                    Search album →
                  </span>
                </div>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* How It Works */}
      <section className="border-t border-slate-200/80 bg-white py-14">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="text-center">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">How It Works</h2>
            <p className="mt-1.5 text-sm text-slate-500">
              Photos are indexed once on upload; searches compare embeddings in milliseconds.
            </p>
          </div>

          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                step: '01',
                title: 'Upload & Auto-Index',
                desc: 'Admins upload event albums. Background workers detect faces, align landmarks, and store embeddings in Qdrant.',
              },
              {
                step: '02',
                title: 'Capture Reference Face',
                desc: 'Grant camera permission and snap a clear photo, or upload a portrait. Consent is required before searching.',
              },
              {
                step: '03',
                title: 'Cosine Vector Search',
                desc: 'Your reference face is converted to a 512-D ArcFace vector in memory and matched strictly inside authorized albums.',
              },
              {
                step: '04',
                title: 'Preview & Download',
                desc: 'Matching photographs appear deduplicated with similarity scores, face overlays, and short-lived signed download links.',
              },
            ].map((item) => (
              <div
                key={item.step}
                className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5"
              >
                <span className="font-mono text-xs font-bold text-indigo-600">
                  STEP {item.step}
                </span>
                <h3 className="mt-2 text-sm font-bold text-slate-900">{item.title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
