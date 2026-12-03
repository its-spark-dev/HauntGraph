import { useEffect, useRef, useState } from 'react';
import DesignSpecimen from './design/DesignSpecimen';
import { Atmosphere } from './design';
import CompareStored from './investigation/CompareStored';
import { compareIdFromHash } from './investigation/compareRoute';
import Investigation from './investigation/Investigation';
import { LiveAnnouncer } from './investigation/LiveAnnouncer';
import { announce } from './investigation/announcer';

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
 * contains no product data. `#/compare/<id>` opens a stored comparison by id. The full Spectral View arrives in Task 16.
 */
function App() {
  const hash = useHash();
  const compareId = compareIdFromHash(hash);
  const isSpecimen = hash === DESIGN_SYSTEM_ROUTE;
  const title = isSpecimen
    ? 'HauntGraph: design system'
    : compareId
      ? 'HauntGraph: stored comparison'
      : 'HauntGraph: investigation';
  // Route change (not the first load): a hash navigation does not reload the
  // page, so move focus to the new page's heading, name the page in the
  // document title and announce it.
  const first = useRef(true);
  useEffect(() => {
    document.title = title;
    if (first.current) {
      first.current = false;
      return;
    }
    const heading = document.querySelector<HTMLElement>('main h1');
    heading?.focus({ preventScroll: false });
    window.scrollTo(0, 0);
    announce(`${title.replace('HauntGraph: ', '')} page`);
  }, [hash, title]);
  return (
    <>
      <Atmosphere />
      <LiveAnnouncer />
      {isSpecimen ? (
        <DesignSpecimen />
      ) : compareId ? (
        <CompareStored key={compareId} fixRetestId={compareId} />
      ) : (
        <Investigation />
      )}
    </>
  );
}

export default App;
