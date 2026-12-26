import { useState, useSyncExternalStore } from 'react';
import api from '../../services/api';
import { serviceUnavailable, subscribeToAvailability } from '../../services/availability';

export default function ServiceNotice() {
  const unavailable = useSyncExternalStore(subscribeToAvailability, serviceUnavailable);
  const [checking, setChecking] = useState(false);

  const checkAgain = async () => {
    setChecking(true);
    try {
      await api.get('/papers/categories');
    } catch {
      return;
    } finally {
      setChecking(false);
    }
  };

  if (!unavailable) return null;

  return (
    <section aria-label="Service availability" className="border-b border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100">
      <div className="page-container flex flex-wrap items-center justify-between gap-3 py-4 text-sm">
        <div role="status">
          <p className="font-semibold">Some features are temporarily unavailable</p>
          <p>You can still navigate the site. Please try again shortly.</p>
        </div>
        <button type="button" onClick={checkAgain} disabled={checking} className="shrink-0 rounded-lg border border-current px-4 py-2 font-semibold disabled:opacity-60">
          {checking ? 'Checking…' : 'Check again'}
        </button>
      </div>
    </section>
  );
}
