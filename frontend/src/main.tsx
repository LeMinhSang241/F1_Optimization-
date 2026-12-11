import React, { Component, type ErrorInfo, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';
import './viewer.css';
class ErrorBoundary extends Component<{ children: ReactNode }, { error: string }> {
  state = { error: '' };
  static getDerivedStateFromError(error: Error) {
    return { error: error.message };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('APEX rendering error', error, info);
  }
  render() {
    return this.state.error ? (
      <main className="crash-screen">
        <h1>Something interrupted this workspace.</h1>
        <p>Your persisted experiment data is not affected.</p>
        <pre>{this.state.error}</pre>
        <button onClick={() => window.location.reload()}>Reload interface</button>
      </main>
    ) : (
      this.props.children
    );
  }
}
createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>,
);
