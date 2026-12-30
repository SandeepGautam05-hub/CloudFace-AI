import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import AuthModal from './components/AuthModal';
import Navbar from './components/Navbar';
import { useAuth } from './context/AuthContext';
import AdminPage from './pages/AdminPage';
import CapturePage from './pages/CapturePage';
import HomePage from './pages/HomePage';
import ResultsPage from './pages/ResultsPage';

export default function App() {
  const { user } = useAuth();
  const [page, setPage] = useState('home');
  const [captureMode, setCaptureMode] = useState('camera');
  const [selectedCollectionId, setSelectedCollectionId] = useState(null);
  const [collections, setCollections] = useState([]);
  const [health, setHealth] = useState(null);
  const [searchResult, setSearchResult] = useState(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);

  const loadCollections = useCallback(async () => {
    try {
      const cols = await api.listCollections();
      setCollections(cols);
    } catch {
      setCollections([]);
    }
  }, []);

  const loadHealth = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  }, []);

  useEffect(() => {
    loadCollections();
  }, [loadCollections, user]);

  useEffect(() => {
    loadHealth();
    const timer = setInterval(loadHealth, 12000);
    return () => clearInterval(timer);
  }, [loadHealth]);

  // Redirect away from admin if user logs out or loses role
  useEffect(() => {
    if (page === 'admin' && user?.role !== 'admin') {
      setPage('home');
    }
  }, [page, user]);

  const handleNavigate = (target) => {
    if (target === 'admin' && user?.role !== 'admin') {
      setAuthModalOpen(true);
      return;
    }
    setPage(target);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <Navbar
        activePage={page}
        onNavigate={handleNavigate}
        onOpenAuth={() => setAuthModalOpen(true)}
        hasResults={Boolean(searchResult)}
        health={health}
      />

      <main className="flex-1">
        {page === 'home' && (
          <HomePage
            collections={collections}
            onStartCapture={() => {
              setCaptureMode('camera');
              setSelectedCollectionId(null);
              handleNavigate('capture');
            }}
            onStartUpload={() => {
              setCaptureMode('upload');
              setSelectedCollectionId(null);
              handleNavigate('capture');
            }}
            onSelectCollection={(colId) => {
              setCaptureMode('camera');
              setSelectedCollectionId(colId);
              handleNavigate('capture');
            }}
          />
        )}

        {page === 'capture' && (
          <CapturePage
            collections={collections}
            initialMode={captureMode}
            initialCollectionId={selectedCollectionId}
            onSearchComplete={(result) => {
              setSearchResult(result);
              handleNavigate('results');
            }}
          />
        )}

        {page === 'results' && (
          <ResultsPage
            searchResult={searchResult}
            onNewSearch={() => {
              handleNavigate('capture');
            }}
          />
        )}

        {page === 'admin' && user?.role === 'admin' && (
          <AdminPage onCollectionsChanged={loadCollections} />
        )}
      </main>

      <footer className="border-t border-slate-200 bg-white py-5 text-center text-xs text-slate-500">
        CloudFace AI — AI-Powered Cloud Face Recognition & Photo Retrieval System · Built with React,
        FastAPI, InsightFace (ArcFace), Qdrant & Signed Cloud Storage
      </footer>

      <AuthModal
        isOpen={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onSuccess={(loggedInUser) => {
          loadCollections();
          if (loggedInUser?.role === 'admin') {
            setPage('admin');
          }
        }}
      />
    </div>
  );
}
