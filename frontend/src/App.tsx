import { useEffect, useState } from 'react';
import DesignSpecimen from './design/DesignSpecimen';

/** Hash route that renders the design-system specimen. */
export const DESIGN_SYSTEM_ROUTE = '#/design-system';

function useHash(): string {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return hash;
}

/**
 * App skeleton for HauntGraph.
 *
 * The default view is still the placeholder. The Investigation UI, evidence
 * graph (React Flow), Spectral_View, comparison panels, and the typed API
 * client are implemented in later tasks (16.x). `#/design-system` renders the
 * design-system specimen (Task 10.3), which contains no product data.
 */
function App() {
  const hash = useHash();
  if (hash === DESIGN_SYSTEM_ROUTE) {
    return <DesignSpecimen />;
  }
  return (
    <main className="app-shell">
      <h1>HauntGraph</h1>
      <p>Reported Success vs Verified Outcome.</p>
      <p className="skeleton-note" data-testid="skeleton-note">
        Frontend skeleton — Investigation Interface arrives in later tasks.
      </p>
      <p>
        <a className="app-link" href={DESIGN_SYSTEM_ROUTE}>
          Design system specimen
        </a>
      </p>
    </main>
  );
}
export default App;
