import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Loader2,
  RefreshCw,
  ScanFace,
  ShieldCheck,
  Sliders,
  Upload,
  Users,
  VideoOff,
} from 'lucide-react';
import { api } from '../api';

export default function CapturePage({
  collections,
  initialMode = 'camera',
  initialCollectionId = null,
  onSearchComplete,
}) {
  const [mode, setMode] = useState(initialMode); // 'camera' | 'upload'
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [capturedBlob, setCapturedBlob] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');

  // Multi-face selection
  const [detectedFaces, setDetectedFaces] = useState([]);
  const [selectedFaceIndex, setSelectedFaceIndex] = useState(0);
  const [detectingFaces, setDetectingFaces] = useState(false);

  // Filters & privacy
  const [selectedCollectionIds, setSelectedCollectionIds] = useState(
    initialCollectionId ? [initialCollectionId] : []
  );
  const [threshold, setThreshold] = useState(0.4);
  const [consentConfirmed, setConsentConfirmed] = useState(false);

  // Search state
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState('');

  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const fileInputRef = useRef(null);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  const startCamera = async () => {
    setCameraError('');
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: 'user',
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraActive(true);
    } catch (err) {
      setCameraError(
        err?.name === 'NotAllowedError'
          ? 'Camera permission was denied. Allow camera access in your browser, or switch to Upload Reference Photo.'
          : 'Unable to access webcam. Please check your device or upload a reference photo instead.'
      );
      setCameraActive(false);
    }
  };

  useEffect(() => {
    if (initialCollectionId) {
      setSelectedCollectionIds([initialCollectionId]);
    }
  }, [initialCollectionId]);

  useEffect(() => {
    if (mode === 'camera' && !capturedBlob) {
      startCamera();
    } else {
      stopCamera();
    }
    return () => stopCamera();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const inspectReferenceFaces = async (blobOrFile) => {
    setDetectingFaces(true);
    setDetectedFaces([]);
    setSelectedFaceIndex(0);
    setError('');
    try {
      const file =
        blobOrFile instanceof File
          ? blobOrFile
          : new File([blobOrFile], 'capture.jpg', { type: 'image/jpeg' });
      const faces = await api.detectReferenceFaces(file);
      setDetectedFaces(faces);
      if (faces.length === 0) {
        setError(
          'No clear face was detected in this photo. Retake with better front lighting and keep your face centered.'
        );
      }
    } catch (err) {
      setError(err.message || 'Face detection pre-check failed.');
    } finally {
      setDetectingFaces(false);
    }
  };

  const handleCaptureFrame = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    // Mirror horizontally to match preview
    ctx.translate(canvas.width, 0);
    ctx.scale(-1, 1);
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        stopCamera();
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        const url = URL.createObjectURL(blob);
        setCapturedBlob(blob);
        setPreviewUrl(url);
        inspectReferenceFaces(blob);
      },
      'image/jpeg',
      0.92
    );
  };

  const handleRetake = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setCapturedBlob(null);
    setPreviewUrl('');
    setDetectedFaces([]);
    setSelectedFaceIndex(0);
    setError('');
    if (mode === 'camera') {
      startCamera();
    }
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setError('Please choose a valid JPEG, PNG, or WebP image.');
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const url = URL.createObjectURL(file);
    setCapturedBlob(file);
    setPreviewUrl(url);
    inspectReferenceFaces(file);
  };

  const toggleCollection = (id) => {
    setSelectedCollectionIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSearch = async () => {
    if (!capturedBlob) {
      setError('Capture a face or upload a reference photo first.');
      return;
    }
    if (!consentConfirmed) {
      setError('Please confirm biometric search consent to continue.');
      return;
    }
    setSearching(true);
    setError('');
    try {
      const file =
        capturedBlob instanceof File
          ? capturedBlob
          : new File([capturedBlob], 'reference.jpg', { type: 'image/jpeg' });
      const res = await api.searchFace({
        file,
        collectionIds: selectedCollectionIds,
        threshold,
        selectedFaceIndex,
        consentConfirmed: true,
      });
      onSearchComplete(res);
    } catch (err) {
      setError(err.message || 'Search failed. Please try again.');
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Face Search Studio
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Capture a live face or upload a reference portrait to retrieve authorized cloud matches.
          </p>
        </div>

        {/* Mode toggle */}
        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
          <button
            onClick={() => {
              setMode('camera');
              handleRetake();
            }}
            className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              mode === 'camera'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Camera className="h-3.5 w-3.5" />
            Live Camera
          </button>
          <button
            onClick={() => {
              stopCamera();
              setMode('upload');
              setCapturedBlob(null);
              setPreviewUrl('');
              setDetectedFaces([]);
              setError('');
            }}
            className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              mode === 'upload'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Upload className="h-3.5 w-3.5" />
            Upload Photo
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Dark Viewfinder Studio */}
        <div className="lg:col-span-7">
          <div className="overflow-hidden rounded-3xl border border-slate-800 bg-slate-950 shadow-xl">
            <div className="relative aspect-[4/3] w-full overflow-hidden bg-slate-900">
              {capturedBlob && previewUrl ? (
                <>
                  <img
                    src={previewUrl}
                    alt="Reference capture"
                    className="h-full w-full object-contain"
                  />
                  {detectingFaces && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-950/60 text-white backdrop-blur-xs">
                      <Loader2 className="h-8 w-8 animate-spin text-indigo-400" />
                      <span className="mt-2 text-xs font-medium">
                        Detecting & aligning faces...
                      </span>
                    </div>
                  )}
                </>
              ) : mode === 'camera' ? (
                <>
                  <video
                    ref={videoRef}
                    autoPlay
                    playsInline
                    muted
                    className="h-full w-full -scale-x-100 object-cover"
                  />
                  {/* Oval Positioning Guide */}
                  {cameraActive && (
                    <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                      <div className="relative h-64 w-52 overflow-hidden rounded-[50%] border-2 border-dashed border-emerald-400/80 shadow-[0_0_0_9999px_rgba(2,6,23,0.42)] sm:h-72 sm:w-56">
                        <div className="animate-scanline absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r from-transparent via-emerald-400 to-transparent" />
                      </div>
                      <span className="relative mt-4 rounded-full bg-slate-950/75 px-3 py-1 text-[11px] font-medium text-emerald-300 backdrop-blur">
                        Center your face inside the oval guide
                      </span>
                    </div>
                  )}
                  {cameraError && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-900 px-6 text-center text-white">
                      <VideoOff className="h-10 w-10 text-amber-400" />
                      <p className="mt-3 max-w-sm text-sm text-slate-200">{cameraError}</p>
                      <div className="mt-4 flex gap-2">
                        <button
                          onClick={startCamera}
                          className="rounded-lg bg-slate-800 px-3.5 py-2 text-xs font-semibold hover:bg-slate-700"
                        >
                          Retry Camera
                        </button>
                        <button
                          onClick={() => setMode('upload')}
                          className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold hover:bg-indigo-500"
                        >
                          Upload Photo Instead
                        </button>
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <button
                  onClick={() => fileInputRef.current?.click()}
                  className="flex h-full w-full flex-col items-center justify-center border-2 border-dashed border-slate-700 p-8 text-center transition hover:border-indigo-500 hover:bg-slate-900/60"
                >
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-400">
                    <Upload className="h-7 w-7" />
                  </div>
                  <p className="mt-4 text-sm font-semibold text-white">
                    Click to select a reference photo
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    JPEG, PNG, or WebP · Group photos supported (pick which face to search)
                  </p>
                </button>
              )}

              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handleFileChange}
                className="hidden"
              />
            </div>

            {/* Bottom Controls */}
            <div className="flex items-center justify-between gap-3 border-t border-slate-800 bg-slate-950 px-5 py-4">
              {capturedBlob ? (
                <>
                  <div className="flex items-center gap-2 text-xs text-slate-300">
                    {detectedFaces.length > 0 ? (
                      <>
                        <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                        <span>
                          {detectedFaces.length}{' '}
                          {detectedFaces.length === 1 ? 'face ready' : 'faces detected'}
                        </span>
                      </>
                    ) : (
                      <span className="text-slate-400">
                        {detectingFaces ? 'Analyzing...' : 'Retake for clearer view'}
                      </span>
                    )}
                  </div>
                  <button
                    onClick={handleRetake}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-slate-700"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    {mode === 'camera' ? 'Retake Photo' : 'Choose Another'}
                  </button>
                </>
              ) : mode === 'camera' ? (
                <>
                  <div className="text-xs text-slate-400">
                    Face forward · Avoid strong backlight
                  </div>
                  <button
                    onClick={handleCaptureFrame}
                    disabled={!cameraActive}
                    className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-xs font-bold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:bg-emerald-400 disabled:opacity-40"
                  >
                    <Camera className="h-4 w-4" />
                    Capture Face
                  </button>
                </>
              ) : (
                <>
                  <div className="text-xs text-slate-400">
                    Reference photo is never saved to disk
                  </div>
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Browse File
                  </button>
                </>
              )}
            </div>
          </div>

          {/* Multi-face picker if > 1 detected */}
          {detectedFaces.length > 1 && (
            <div className="mt-4 rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4">
              <div className="flex items-center gap-2 text-xs font-bold text-indigo-900">
                <Users className="h-4 w-4" />
                Multiple faces detected — select which person to search
              </div>
              <div className="mt-3 flex flex-wrap gap-3">
                {detectedFaces.map((face) => {
                  const active = face.index === selectedFaceIndex;
                  return (
                    <button
                      key={face.index}
                      onClick={() => setSelectedFaceIndex(face.index)}
                      className={`group relative overflow-hidden rounded-xl border-2 transition ${
                        active
                          ? 'border-indigo-600 ring-2 ring-indigo-200'
                          : 'border-white opacity-80 hover:opacity-100'
                      }`}
                    >
                      {face.crop_data_url && (
                        <img
                          src={face.crop_data_url}
                          alt={`Face ${face.index + 1}`}
                          className="h-20 w-20 object-cover"
                        />
                      )}
                      <div
                        className={`absolute inset-x-0 bottom-0 py-0.5 text-center text-[10px] font-bold ${
                          active
                            ? 'bg-indigo-600 text-white'
                            : 'bg-slate-900/75 text-slate-200'
                        }`}
                      >
                        Face #{face.index + 1} · {Math.round(face.detection_quality * 100)}%
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Right: Search Configuration & Consent */}
        <div className="space-y-4 lg:col-span-5">
          <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Sliders className="h-4 w-4 text-indigo-600" />
              Search Parameters
            </h2>

            {/* Collection Filter */}
            <div className="mt-5">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700">
                  Target Collections
                </label>
                {selectedCollectionIds.length > 0 && (
                  <button
                    onClick={() => setSelectedCollectionIds([])}
                    className="text-[11px] font-medium text-indigo-600 hover:underline"
                  >
                    Search all
                  </button>
                )}
              </div>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Leave unselected to search every collection you are authorized to view.
              </p>

              <div className="mt-2.5 max-h-44 space-y-1.5 overflow-y-auto pr-1">
                {collections.map((col) => {
                  const checked = selectedCollectionIds.includes(col.collection_id);
                  return (
                    <label
                      key={col.collection_id}
                      className={`flex cursor-pointer items-center justify-between rounded-xl border px-3 py-2 text-xs transition ${
                        checked
                          ? 'border-indigo-300 bg-indigo-50/70 text-indigo-900'
                          : 'border-slate-200 bg-slate-50/50 text-slate-700 hover:border-slate-300'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleCollection(col.collection_id)}
                          className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                        />
                        <span className="font-medium">{col.collection_name}</span>
                      </span>
                      <span className="font-mono text-[10px] text-slate-500">
                        {col.indexed_count} img
                      </span>
                    </label>
                  );
                })}
                {collections.length === 0 && (
                  <div className="rounded-xl border border-dashed border-slate-200 p-3 text-center text-xs text-slate-400">
                    No collections available yet.
                  </div>
                )}
              </div>
            </div>

            {/* Similarity Threshold */}
            <div className="mt-6">
              <div className="flex items-center justify-between text-xs">
                <label className="font-semibold text-slate-700">
                  Cosine Similarity Threshold
                </label>
                <span className="rounded-md bg-indigo-50 px-2 py-0.5 font-mono font-bold text-indigo-700">
                  {threshold.toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                min="0.25"
                max="0.75"
                step="0.01"
                value={threshold}
                onChange={(e) => setThreshold(parseFloat(e.target.value))}
                className="mt-2.5 h-2 w-full cursor-pointer appearance-none rounded-lg bg-slate-200 accent-indigo-600"
              />
              <div className="mt-1 flex justify-between text-[10px] text-slate-500">
                <span>Broad (0.25)</span>
                <span>Balanced (0.40)</span>
                <span>Strict (0.75)</span>
              </div>
            </div>

            {/* Biometric Consent */}
            <label className="mt-6 flex cursor-pointer items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50/60 p-3.5 text-xs text-emerald-950">
              <input
                type="checkbox"
                checked={consentConfirmed}
                onChange={(e) => setConsentConfirmed(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-emerald-400 text-emerald-600 focus:ring-emerald-500"
              />
              <span>
                <span className="font-semibold">Consent & Privacy Confirmation:</span> I confirm I
                have authorization to search using this face. Reference images are processed in
                memory and discarded immediately.
              </span>
            </label>

            {error && (
              <div className="mt-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              onClick={handleSearch}
              disabled={searching || !capturedBlob || !consentConfirmed || detectedFaces.length === 0}
              className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3.5 text-sm font-bold text-white shadow-lg shadow-indigo-200 transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {searching ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Searching cloud index...
                </>
              ) : (
                <>
                  <ScanFace className="h-4 w-4" />
                  Search Matching Photographs
                </>
              )}
            </button>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white px-4 py-3.5 text-[11px] leading-relaxed text-slate-600">
            <div className="flex items-center gap-1.5 font-semibold text-slate-800">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              Biometric Data Protection
            </div>
            <p className="mt-1">
              Similarity scores reflect mathematical closeness between ArcFace embeddings, not
              definitive proof of identity. Protected collections require authorization before any
              image preview or download URL is signed.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
