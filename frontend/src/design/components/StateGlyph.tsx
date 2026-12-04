import {
  ICON_PATHS,
  MARK_PATHS,
  SHAPE_PATHS,
  presentationOf,
  type GlyphSpec,
  type StateRef,
} from '../states';

export interface GlyphSvgProps {
  spec: GlyphSpec;
  /** Pixel size (square). */
  size?: number;
  /** Text alternative. Omit together with `decorative` never; see below. */
  label?: string;
  /** Hide from assistive tech (use when adjacent text already names it). */
  decorative?: boolean;
  className?: string;
}

/**
 * Low-level glyph renderer: an outline SHAPE plus an inner MARK. Shape,
 * dash pattern and fill carry the meaning, so it survives grayscale.
 * Colour comes from `currentColor`.
 */
export function GlyphSvg({
  spec,
  size = 20,
  label,
  decorative = false,
  className,
}: GlyphSvgProps) {
  const a11y = decorative
    ? { 'aria-hidden': true as const }
    : { role: 'img' as const, 'aria-label': label };
  const icon = spec.icon ? ICON_PATHS[spec.icon] : null;
  return (
    <svg
      className={`hg-glyph${className ? ` ${className}` : ''}`}
      viewBox="0 0 24 24"
      width={size}
      height={size}
      focusable="false"
      data-shape={spec.shape}
      data-icon={spec.icon}
      data-mark={spec.mark}
      data-dashed={spec.dashed ? 'true' : 'false'}
      data-filled={spec.filled ? 'true' : 'false'}
      {...a11y}
    >
      <path
        className="hg-glyph__shape"
        d={icon ? icon.outline : SHAPE_PATHS[spec.shape]}
      />
      <path
        className="hg-glyph__mark"
        d={icon ? icon.detail : MARK_PATHS[spec.mark]}
      />
    </svg>
  );
}

export interface StateGlyphProps {
  state: StateRef;
  size?: number;
  /** Set when a visible text label sits next to the glyph. */
  decorative?: boolean;
  className?: string;
}

/** Shape + glyph for any state, with the state label as its text alternative. */
export function StateGlyph({
  state,
  size,
  decorative,
  className,
}: StateGlyphProps) {
  const p = presentationOf(state);
  return (
    <GlyphSvg
      spec={p.glyph}
      size={size}
      label={p.label}
      decorative={decorative}
      className={className}
    />
  );
}
