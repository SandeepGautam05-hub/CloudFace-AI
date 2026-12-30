import React, { useState } from 'react';
import {
  Camera,
  Clock,
  Download,
  FolderOpen,
  Info,
  Maximize2,
  ScanFace,
  Users,
} from 'lucide-react';
import { resolveUrl } from '../api';
import LightboxModal from '../components/LightboxModal';

export default function ResultsPage({ searchResult, onNewSearch }) {
  const [selectedMatch, setSelectedMatch] = useState(null);
  const [collectionFilter, setCollectionFilter] = useState('all');

  if (!searchResult) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-20 text-center">
        <ScanFace className="mx-auto h-12 w-12 text-slate-300" />
        <h2 className="mt-4 text-xl font-bold text-slate-900">No search results yet</h2>
        <p className="mt-1 text-sm text-slate-500">
          Capture a face or upload a reference photo to discover matching cloud photographs.
        </p>
        <button
          onClick={onNewSearch}
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          <Camera className="h-4 w-4" />
          Start Face Search
        </button>
      </div>
    );
  }

  const matches = searchResult.matches || [];
  const uniqueCollections = Array.from(
    new Map(matches.map((m) => [m.collection_id, m.collection_name])).entries()
  );

  const visibleMatches =
    collectionFilter === 'all'
      ? matches
      : matches.filter((m) => m.collection_id === collectionFilter);

  const lat = searchResult.latency || {
    embed_ms: 0,
    vector_search_ms: 0,
    resolve_ms: 0,
    total_ms: 0,
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
            <ScanFace className="h-3.5 w-3.5" />
            Threshold ≥ {searchResult.threshold.toFixed(2)}
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {matches.length} Matching {matches.length === 1 ? 'Photograph' : 'Photographs'}
          </h1>
          <p className="mt-1 text-xs font-mono text-slate-500">
            request_id: {searchResult.request_id}
          </p>
        </div>

        <button
          onClick={onNewSearch}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
        >
          <Camera className="h-4 w-4" />
          New Face Search
        </button>
      </div>

      {/* Latency Breakdown Bar (PDF Section 12 Performance) */}
      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: 'Reference Embedding', val: `${lat.embed_ms.toFixed(1)} ms`, sub: 'SCRFD + ArcFace' },
          { label: 'Vector Search', val: `${lat.vector_search_ms.toFixed(1)} ms`, sub: 'Qdrant Cosine ANN' },
          { label: 'Resolve & Sign URLs', val: `${lat.resolve_ms.toFixed(1)} ms`, sub: 'Auth + Dedup' },
          { label: 'Total Server Latency', val: `${lat.total_ms.toFixed(1)} ms`, sub: 'Excludes image load' },
        ].map((metric, idx) => (
          <div
            key={metric.label}
            className={`rounded-2xl border p-4 ${
              idx === 3
                ? 'border-indigo-200 bg-indigo-50/70'
                : 'border-slate-200 bg-white'
            }`}
          >
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              <Clock className="h-3.5 w-3.5" />
              {metric.label}
            </div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-900">{metric.val}</div>
            <div className="mt-0.5 text-[11px] text-slate-500">{metric.sub}</div>
          </div>
        ))}
      </div>

      {/* Collection filter chips */}
      {uniqueCollections.length > 1 && (
        <div className="mt-6 flex flex-wrap items-center gap-2">
          <button
            onClick={() => setCollectionFilter('all')}
            className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
              collectionFilter === 'all'
                ? 'bg-slate-900 text-white'
                : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            All ({matches.length})
          </button>
          {uniqueCollections.map(([cid, cname]) => (
            <button
              key={cid}
              onClick={() => setCollectionFilter(cid)}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                collectionFilter === cid
                  ? 'bg-indigo-600 text-white'
                  : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              {cname}
            </button>
          ))}
        </div>
      )}

      {/* Results Gallery */}
      {visibleMatches.length === 0 ? (
        <div className="mt-8 rounded-3xl border border-dashed border-slate-300 bg-white p-14 text-center">
          <Info className="mx-auto h-10 w-10 text-slate-300" />
          <h3 className="mt-3 text-base font-bold text-slate-800">No matches found</h3>
          <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">
            {searchResult.message ||
              'Try lowering the cosine similarity threshold slightly or uploading more photos in the Admin Console.'}
          </p>
          <button
            onClick={onNewSearch}
            className="mt-5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Adjust Threshold & Retry
          </button>
        </div>
      ) : (
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {visibleMatches.map((match) => (
            <div
              key={match.image_id}
              className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
            >
              <div
                onClick={() => setSelectedMatch(match)}
                className="relative aspect-[4/3] cursor-pointer overflow-hidden bg-slate-100"
              >
                <img
                  src={resolveUrl(match.preview_url)}
                  alt={match.original_filename}
                  loading="lazy"
                  className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                />
                <div className="absolute left-3 top-3 flex items-center gap-1 rounded-full bg-slate-950/80 px-2.5 py-1 text-[11px] font-bold text-emerald-300 backdrop-blur">
                  <ScanFace className="h-3.5 w-3.5" />
                  {match.similarity_score.toFixed(3)}
                </div>
                <div className="absolute inset-0 flex items-center justify-center bg-slate-950/0 opacity-0 transition group-hover:bg-slate-950/30 group-hover:opacity-100">
                  <span className="inline-flex items-center gap-1 rounded-lg bg-white/95 px-3 py-1.5 text-xs font-semibold text-slate-900 shadow">
                    <Maximize2 className="h-3.5 w-3.5" />
                    Preview
                  </span>
                </div>
              </div>

              <div className="flex flex-1 flex-col p-3.5">
                <div className="truncate text-xs font-bold text-slate-900">
                  {match.original_filename}
                </div>
                <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                  <span className="flex items-center gap-1 truncate">
                    <FolderOpen className="h-3 w-3 shrink-0" />
                    {match.collection_name}
                  </span>
                  <span className="flex shrink-0 items-center gap-1">
                    <Users className="h-3 w-3" />
                    {match.face_count}
                  </span>
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5">
                  <button
                    onClick={() => setSelectedMatch(match)}
                    className="text-[11px] font-semibold text-indigo-600 hover:underline"
                  >
                    View face box
                  </button>
                  {match.can_download && match.download_url ? (
                    <a
                      href={resolveUrl(match.download_url)}
                      download={match.original_filename}
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-700 transition hover:bg-indigo-600 hover:text-white"
                    >
                      <Download className="h-3 w-3" />
                      Download
                    </a>
                  ) : (
                    <span className="text-[10px] font-medium text-slate-400">Preview only</span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <LightboxModal match={selectedMatch} onClose={() => setSelectedMatch(null)} />
    </div>
  );
}
