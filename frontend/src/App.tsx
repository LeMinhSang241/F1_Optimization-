import { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { api } from './api';
import { usePersisted } from './hooks';
import { errorText, type Catalog, type Setup } from './types';
import { ErrorNotice } from './components/ui';
import { LabPage } from './pages/LabPage';
import { ExperimentsPage } from './pages/ExperimentsPage';
import { ResultsPage } from './pages/ResultsPage';
import { ModelsTracksPage } from './pages/ModelsTracksPage';
type Page = 'viewer' | 'analysis' | 'experiments';
const nav = [
  { id: 'viewer' as const, label: 'Race Viewer' },
  { id: 'analysis' as const, label: 'Analysis' },
  { id: 'experiments' as const, label: 'Full Experiments' },
];
export default function App() {
  const [savedPage, setPage] = usePersisted<Page>('apex:viewer-page:v3', 'viewer');
  const page = nav.some((item) => item.id === savedPage) ? savedPage : 'viewer';
  const [analysisTab, setAnalysisTab] = useState<'results' | 'models'>('results');
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [version, setVersion] = useState('');
  const [error, setError] = useState('');
  const [resultId, setResultId] = usePersisted<string | null>('apex:selected-experiment', null);
  const [importedSetup, setImportedSetup] = useState<Setup | null>(null);
  const connect = useCallback(() => {
    setError('');
    const controller = new AbortController();
    void Promise.all([api.catalog(controller.signal), api.health(controller.signal)])
      .then(([data, health]) => {
        setCatalog(data);
        setVersion(health.version);
      })
      .catch((issue) => {
        if (issue.name !== 'AbortError') setError(errorText(issue));
      });
    return () => controller.abort();
  }, []);
  useEffect(() => connect(), [connect]);
  const consumeImport = useCallback(() => setImportedSetup(null), []);
  const openResults = (id: string) => {
    setResultId(id);
    setAnalysisTab('results');
    setPage('analysis');
    window.scrollTo({ top: 0 });
  };
  const useSetup = (setup: Setup) => {
    setImportedSetup(setup);
    setPage('viewer');
  };
  return (
    <div className={`viewer-app page-${page}`}>
      <header className="app-navigation">
        <button
          className="compact-brand"
          aria-label="APEX Race Viewer"
          onClick={() => setPage('viewer')}
        >
          <svg width="16" height="14" viewBox="0 0 16 14" fill="none" aria-hidden="true">
            <path d="M8 1L15 13H11.6L8 6.6L4.4 13H1L8 1Z" fill="currentColor" />
          </svg>
          <strong>APEX</strong>
        </button>
        <nav aria-label="Main navigation">
          {nav.map((item) => (
            <button
              key={item.id}
              aria-label={item.label}
              aria-current={page === item.id ? 'page' : undefined}
              className={page === item.id ? 'active' : ''}
              onClick={() => {
                setPage(item.id);
                window.scrollTo({ top: 0 });
              }}
            >
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div
          className="connection-status"
          title={`Trusted local backend ${window.location.host}${version ? ` - v${version}` : ''}`}
        >
          <span className={catalog ? 'live-dot' : 'offline-dot'} />
          <span>{catalog ? `Local engine${version ? ` · v${version}` : ''}` : 'Offline'}</span>
          {!catalog && (
            <button
              className="icon-button"
              aria-label="Retry API connection"
              onClick={() => connect()}
            >
              <RefreshCw size={13} />
            </button>
          )}
        </div>
      </header>
      {error && (
        <div className="connection-error">
          <ErrorNotice message={`Local API unavailable: ${error}`} />
        </div>
      )}
      <main
        key={page}
        className={`three-page-content ${page === 'viewer' ? 'race-page-content' : ''}`}
      >
        {page === 'viewer' ? (
          <LabPage
            catalog={catalog}
            importedSetup={importedSetup}
            onConsumeImport={consumeImport}
          />
        ) : page === 'analysis' ? (
          <div className="analysis-page">
            <div className="page-subbar">
              <div className="subbar-segmented">
                <button
                  className={analysisTab === 'results' ? 'active' : ''}
                  onClick={() => setAnalysisTab('results')}
                >
                  Plots &amp; data
                </button>
                <button
                  className={analysisTab === 'models' ? 'active' : ''}
                  onClick={() => setAnalysisTab('models')}
                >
                  Models &amp; tracks
                </button>
              </div>
              <span className="subbar-meta">Recorded evidence · explicit provenance</span>
            </div>
            <div className="analysis-body">
              {analysisTab === 'results' ? (
                <ResultsPage selectedId={resultId} onSelect={setResultId} />
              ) : (
                <ModelsTracksPage catalog={catalog} onUseSetup={useSetup} />
              )}
            </div>
          </div>
        ) : (
          <ExperimentsPage catalog={catalog} onOpenResults={openResults} />
        )}
      </main>
      {page !== 'viewer' && (
        <footer className="minimal-footer">
          <span>Local research software - estimated, uncalibrated dynamics</span>
          <a href="/THIRD_PARTY_NOTICES.txt" target="_blank" rel="noreferrer">
            Open-source notices
          </a>
        </footer>
      )}
    </div>
  );
}
