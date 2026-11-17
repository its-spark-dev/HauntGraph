/**
 * Regenerates `tokens.css` from `tokens.ts` (run via `npm run tokens:css`).
 * Not imported by the app bundle.
 */
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { renderTokensCss } from './tokens';

const target = fileURLToPath(new URL('./tokens.css', import.meta.url));
writeFileSync(target, renderTokensCss());
console.log(`wrote ${target}`);
