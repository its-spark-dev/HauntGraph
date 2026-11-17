/**
 * Narrow wire strings to the closed vocabularies in `domain/types`.
 * Unknown values return `null`; callers must show them as plain text rather
 * than invent a state.
 */
import {
  CLAIM_ALIGNMENT_VALUES,
  EVIDENCE_CLASSIFICATION_VALUES,
  OBSERVATION_STATUS_VALUES,
  OBSERVATION_TYPE_VALUES,
  TOOL_OUTCOME_VALUES,
  VERDICT_VALUES,
  type ClaimAlignment,
  type EvidenceClassification,
  type ObservationStatus,
  type ObservationType,
  type ToolOutcome,
  type Verdict,
} from '../domain/types';

function narrow<T extends string>(
  values: readonly T[],
  value: string | null | undefined,
): T | null {
  return values.find((v) => v === value) ?? null;
}

export const asVerdict = (v: string | null | undefined): Verdict | null =>
  narrow(VERDICT_VALUES, v);
export const asAlignment = (
  v: string | null | undefined,
): ClaimAlignment | null => narrow(CLAIM_ALIGNMENT_VALUES, v);
export const asClassification = (
  v: string | null | undefined,
): EvidenceClassification | null => narrow(EVIDENCE_CLASSIFICATION_VALUES, v);
export const asToolOutcome = (
  v: string | null | undefined,
): ToolOutcome | null => narrow(TOOL_OUTCOME_VALUES, v);
export const asObservationType = (
  v: string | null | undefined,
): ObservationType | null => narrow(OBSERVATION_TYPE_VALUES, v);
export const asObservationStatus = (
  v: string | null | undefined,
): ObservationStatus | null => narrow(OBSERVATION_STATUS_VALUES, v);
