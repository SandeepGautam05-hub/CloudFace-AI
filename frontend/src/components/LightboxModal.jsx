import React, { useState } from 'react';
import { Download, Eye, EyeOff, FolderOpen, ScanFace, Users, X } from 'lucide-react';
import { resolveUrl } from '../api';

export default function LightboxModal({ match, onClose }) {
  const [showBoxes, setShowBoxes] = useState(true);

  if (!match) return null;

  const w = match.image_width || 1000;
  const h = match.image_height || 1000;
  const matchedBox = match.bounding_box;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-3 backdrop-blur-sm sm:p-6"
      onClick={onClose}
    >
      <div
        className="relative flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700/80 bg-slate-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top bar */}
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3 text-white sm:px-5">
          <div className="min-w-0">
            <h3 className="truncate text-sm font-semibold">{match.original_filename}</h3>
            <div className="mt-0.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
              <span className="flex items-center gap-1">
                <FolderOpen className="h-3.5 w-3.5" />
                {match.collection_name}
              </span>
              <span className="flex items-center gap-1">
                <Users className="h-3.5 w-3.5" />
                {match.face_count} {match.face_count === 1 ? 'face' : 'faces'} detected
              </span>
              <span className="font-mono text-emerald-400">
                cosine: {match.similarity_score.toFixed(4)}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowBoxes((v) => !v)}
              className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
            >
              {showBoxes ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Face Box</span>
            </button>

            {match.can_download && match.download_url && (
              <a
                href={resolveUrl(match.download_url)}
                download={match.original_filename}
                className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </a>
            )}

            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Image + SVG face overlay */}
        <div className="relative flex flex-1 items-center justify-center overflow-auto bg-black/50 p-3 sm:p-6">
          <div className="relative inline-block max-h-[72vh]">
            <img
              src={resolveUrl(match.preview_url)}
              alt={match.original_filename}
              className="max-h-[72vh] w-auto rounded-lg object-contain"
            />
            {showBoxes && matchedBox && matchedBox.x2 > matchedBox.x1 && (
              <svg
                viewBox={`0 0 ${w} ${h}`}
                className="pointer-events-none absolute inset-0 h-full w-full"
                preserveAspectRatio="xMidYMid meet"
              >
                {/* Other faces subtle dashed box */}
                {(match.all_faces || []).map((f, idx) => {
                  const isMatched =
                    Math.abs(f.x1 - matchedBox.x1) < 2 && Math.abs(f.y1 - matchedBox.y1) < 2;
                  if (isMatched) return null;
                  return (
                    <rect
                      key={idx}
                      x={f.x1}
                      y={f.y1}
                      width={f.x2 - f.x1}
                      height={f.y2 - f.y1}
                      fill="none"
                      stroke="rgba(148,163,184,0.55)"
                      strokeWidth={Math.max(2, w * 0.0025)}
                      strokeDasharray="6 6"
                      rx={6}
                    />
                  );
                })}
                {/* Matched face highlighted */}
                <rect
                  x={matchedBox.x1}
                  y={matchedBox.y1}
                  width={matchedBox.x2 - matchedBox.x1}
                  height={matchedBox.y2 - matchedBox.y1}
                  fill="rgba(52, 211, 153, 0.08)"
                  stroke="#34d399"
                  strokeWidth={Math.max(3, w * 0.004)}
                  rx={8}
                />
              </svg>
            )}
          </div>
        </div>

        {/* Footer note */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 px-5 py-2.5 text-[11px] text-slate-400">
          <div className="flex items-center gap-1.5">
            <ScanFace className="h-3.5 w-3.5 text-emerald-400" />
            Similarity score ({match.similarity_score.toFixed(4)}) measures embedding closeness, not legal proof of identity.
          </div>
          <div className="font-mono">
            {w} × {h} px
          </div>
        </div>
      </div>
    </div>
  );
}
