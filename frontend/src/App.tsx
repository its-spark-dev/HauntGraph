import { useEffect, useState } from 'react';
import DesignSpecimen from './design/DesignSpecimen';
import Investigation from './investigation/Investigation';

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
 * App root. The default view is the proof-of-concept Investigation (Task 10.2);
 * `#/design-system` renders the design-system specimen (Task 10.3), which
 * contains no product data. The full Spectral View arrives in Task 16.
 */
function App() {
  const hash = useHash();
  if (hash === DESIGN_SYSTEM_ROUTE) {
    return <DesignSpecimen />;
  }
  return <Investigation />;
}

export default App;
