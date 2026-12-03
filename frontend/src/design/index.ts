/** Public surface of the HauntGraph design system. */
export * from './tokens';
export * from './states';
export * from './metaphors';
export * from './ids';
export { effectFor, intensityFor, stateColorStyle } from './stateStyle';
export { GlyphSvg, StateGlyph } from './components/StateGlyph';
export type { GlyphSvgProps, StateGlyphProps } from './components/StateGlyph';
export { StateBadge } from './components/StateBadge';
export type { StateBadgeProps } from './components/StateBadge';
export { VerdictBadge } from './components/VerdictBadge';
export type { VerdictBadgeProps } from './components/VerdictBadge';
export { AlignmentBadge } from './components/AlignmentBadge';
export type { AlignmentBadgeProps } from './components/AlignmentBadge';
export { EvidenceClassTag } from './components/EvidenceClassTag';
export type { EvidenceClassTagProps } from './components/EvidenceClassTag';
export { ProvenanceSeal } from './components/ProvenanceSeal';
export type { ProvenanceSealProps } from './components/ProvenanceSeal';
export { IdChip } from './components/IdChip';
export type { IdChipProps } from './components/IdChip';
export { PanelFrame, ClaimOutcomePanels } from './components/PanelFrame';
export type {
  PanelFrameProps,
  PanelSlot,
  ClaimOutcomePanelsProps,
} from './components/PanelFrame';
export { LabNotice } from './components/LabNotice';
export type { LabNoticeKind, LabNoticeProps } from './components/LabNotice';
export { ReactFlowNodeFrame } from './components/ReactFlowNodeFrame';
export type { ReactFlowNodeFrameProps } from './components/ReactFlowNodeFrame';
export { TimelineRow } from './components/TimelineRow';
export type { TimelineRowProps } from './components/TimelineRow';
export { Atmosphere } from './components/Atmosphere';
export {
  SpectralTrace,
  GhostOutline,
  ForensicLens,
  EvidenceChain,
  VerifiedSeal,
} from './components/Motifs';
export type { MotifProps } from './components/Motifs';
