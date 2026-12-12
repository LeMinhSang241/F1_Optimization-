import { useEffect, useState } from 'react';
import { ApiError, api } from './api';
import { activeJob, errorText, type Job } from './types';

export function usePersisted<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const stored = localStorage.getItem(key);
      return stored ? (JSON.parse(stored) as T) : initial;
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* Private browsing/storage quotas should not break runs. */
    }
  }, [key, value]);
  return [value, setValue] as const;
}

export function useJob(jobId: string | null, onNotFound?: () => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    setJob(null);
    setError('');
    if (!jobId) return;
    let alive = true;
    let timer: number | undefined;
    const controller = new AbortController();
    const poll = async () => {
      try {
        const next = await api.job(jobId, controller.signal);
        if (!alive) return;
        setJob(next);
        if (activeJob(next)) timer = window.setTimeout(poll, 700);
      } catch (issue) {
        if (!alive || (issue instanceof DOMException && issue.name === 'AbortError')) return;
        if (issue instanceof ApiError && issue.status === 404) {
          onNotFound?.();
          return;
        }
        setError(errorText(issue));
      }
    };
    void poll();
    return () => {
      alive = false;
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [jobId]);
  return { job, error };
}
