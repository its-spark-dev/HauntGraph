/**
 * Minimal App skeleton for HauntGraph.
 *
 * This is intentionally a placeholder. The Investigation UI, evidence graph
 * (React Flow), Spectral_View, comparison panels, and the typed API client are
 * implemented in later tasks (16.x). This component only proves the frontend
 * toolchain (Vite + React + TypeScript + React Query provider) builds and runs.
 */
function App() {
  return (
    <main className="app-shell">
      <h1>HauntGraph</h1>
      <p>Reported Success vs Verified Outcome.</p>
      <p className="skeleton-note" data-testid="skeleton-note">
        Frontend skeleton — Investigation Interface arrives in later tasks.
      </p>
    </main>
  );
}

export default App;
