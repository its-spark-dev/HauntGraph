import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from './App.tsx';
import './index.css';

// Queries opt in to their own retry policy (see api/hooks.ts).
const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false } },
});

// Theme-off review hook: `?halloween=off` renders without the Halloween layer
// (see design.css section 6). Verdicts, alignments and labels are unchanged.
if (new URLSearchParams(window.location.search).get('halloween') === 'off') {
  document.body.dataset.halloween = 'off';
}

const rootElement = document.getElementById('root');
if (!rootElement) {
  throw new Error('Root element #root not found');
}

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
