/**
 * Resolves a `StateRef` to its themed effect and colour variables.
 * Pure helpers shared by every primitive; no React here.
 */
import type { CSSProperties } from 'react';
import {
  alignmentEffect,
  fixEvidenceEffect,
  hauntingIntensity,
  observationStatusEffect,
  observationTypeEffect,
  toolOutcomeEffect,
  verdictEffect,
  type HauntingLevel,
  type MetaphorId,
} from './metaphors';
import type { StateRef } from './states';
import { cssVar } from './tokens';

/** The themed effect bound to a state, or null when the state has none. */
export function effectFor(ref: StateRef): MetaphorId | null {
  switch (ref.domain) {
    case 'verdict':
      return verdictEffect[ref.value];
    case 'alignment':
      return alignmentEffect[ref.value];
    case 'toolOutcome':
      return toolOutcomeEffect[ref.value];
    case 'observationType':
      return observationTypeEffect[ref.value];
    case 'observationStatus':
      return observationStatusEffect[ref.value];
    case 'provenance':
      return fixEvidenceEffect[
        ref.value === 'verified' ? 'verified_git' : 'unverified'
      ];
    case 'classification':
      return null;
  }
}

/** Haunting level for verdicts; 0 for every other domain. */
export function intensityFor(ref: StateRef): HauntingLevel {
  return ref.domain === 'verdict' ? hauntingIntensity[ref.value] : 0;
}

/** Token group holding `{fg, tint}` for a domain, or null for neutral. */
function colorGroup(ref: StateRef): string | null {
  switch (ref.domain) {
    case 'verdict':
      return 'verdict';
    case 'alignment':
      return 'alignment';
    case 'classification':
      return 'evidence';
    case 'provenance':
      return 'provenance';
    default:
      return null;
  }
}

/**
 * Inline custom properties `--hg-s-fg` / `--hg-s-tint` for a state. Domains
 * without colour tokens (tool outcome, observation type/status) fall back to
 * the neutral secondary text on the overlay surface.
 */
export function stateColorStyle(ref: StateRef): CSSProperties {
  const group = colorGroup(ref);
  const fg = group
    ? cssVar(['color', group, ref.value, 'fg'])
    : cssVar(['color', 'text', 'secondary']);
  const tint = group
    ? cssVar(['color', group, ref.value, 'tint'])
    : cssVar(['color', 'surface', 'overlay']);
  return { '--hg-s-fg': fg, '--hg-s-tint': tint } as CSSProperties;
}
