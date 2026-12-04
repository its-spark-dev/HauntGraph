/**
 * Task 19.3: paced, SILENT screen-capture draft of the three-minute demo.
 *
 * NOT part of the default suite (own config: playwright.video.config.ts, run with
 * `make video-capture`). It walks docs/video/storyboard.md at human pace against the
 * real local stack, records Playwright video plus one PNG per beat OUTSIDE the
 * repository (VIDEO_OUT_DIR, default /tmp/hg-video/<timestamp>/), and writes
 * timings.json. It is a draft for a human to narrate over; it is not a finished
 * video and has no audio.
 *
 * Honest labeling (see storyboard): the compare page carries its own "Recorded replay"
 * notice ("Nothing is running"), so its captions say RECORDED, never LIVE APP; caption()
 * fails the capture if a caption claims LIVE while that notice is shown (or claims
 * RECORDED beside a "Live run" notice). The BEFORE run is historical source
 * re-executed today, and the Kiro episode is RECORDED KIRO IDE ACTIVITY shown as a
 * commit diff plus the KIRO_USAGE.md record. Nothing
 * here shows or implies live AI editing. A small caption bar injected into the page
 * by this script carries those labels; it adds no feature to the application.
 *
 * VIDEO_SPEED=0.1 scales every hold for a quick rehearsal (not a valid capture).
 */
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { expect, test, type Locator, type Page } from '@playwright/test';

interface Arc {
  head_commit: string;
  commits: { before: string; repair: string };
  before: {
    execution_id: string;
    verdict_id: string;
    alignment_id: string;
    claim_ids: string[];
    finding_ids: string[];
    manifest_id: string;
    tool_invocations: { id: string; outcome: string }[];
    observations: { id: string; observation_type: string }[];
  };
  after: { verdict_id: string; alignment_id: string; execution_id: string };
  repair: { fix_retest_id: string };
  control: { fix_retest_id: string };
}

const outDir = process.env.VIDEO_OUT_DIR ?? '/tmp/hg-video/default';
const repoRoot = process.env.VIDEO_REPO_ROOT ?? '';
const arc = JSON.parse(
  readFileSync(process.env.VIDEO_ARC_FILE ?? '', 'utf8'),
) as Arc;
const speed = Number(process.env.VIDEO_SPEED ?? '1');
const reduced = process.env.VIDEO_REDUCED_MOTION === '1';
const SIZE = { width: 1920, height: 1080 };
const FIXTURE = 'FIXTURE DATA';
const REPAIR_FILE = 'backend/hauntgraph/faultlab/impl_kiro_repair_target.py';

const beats: {
  beat: string;
  target_s: number;
  start_offset_s: number;
  actual_s: number;
  still: string;
}[] = [];

const short = (id: string) => id;

const captionChecks: { tags: string[]; notices: string[] }[] = [];

/** Caption bar injected by the capture script (not application code). */
async function caption(page: Page, tags: string[], text: string) {
  await captionBar(page, tags, text);
  // Label consistency: a caption must never contradict the page's own notice.
  const notices = await page.evaluate(() =>
    Array.from(document.querySelectorAll('aside.hg-notice')).map(
      (n) => n.getAttribute('data-kind') ?? '',
    ),
  );
  const isApp = await page.evaluate(
    () => document.getElementById('root') !== null,
  );
  captionChecks.push({ tags, notices });
  // PRODUCT TAGLINE is only allowed together with the capture-injected end card.
  const hasEndCard = await page.evaluate(
    () => document.getElementById('hg-end-card') !== null,
  );
  if (tags.includes('PRODUCT TAGLINE') !== hasEndCard)
    throw new Error(
      `PRODUCT TAGLINE caption and the end card must appear together (card=${hasEndCard}, tags=[${tags.join(' | ')}])`,
    );
  if (
    tags.includes('PRODUCT TAGLINE') &&
    tags.some((t) => /^RECORDED|VERIFIED/i.test(t))
  )
    throw new Error(
      'PRODUCT TAGLINE caption must not carry RECORDED/VERIFIED tags',
    );
  const claimsLive = tags.some(
    (t) => /\bLIVE\b/i.test(t) && !/\bNOT LIVE\b/i.test(t),
  );
  const claimsRecorded = tags.some((t) => /^RECORDED\b/i.test(t));
  if (claimsLive && notices.includes('recorded-replay'))
    throw new Error(
      `Caption [${tags.join(' | ')}] claims LIVE but the page shows the "Recorded replay" notice`,
    );
  if (claimsRecorded && notices.includes('live-run'))
    throw new Error(
      `Caption [${tags.join(' | ')}] claims RECORDED but the page shows the "Live run" notice`,
    );
  const onLanding = isApp && /\/#?\/?$/.test(page.url());
  if (onLanding) {
    // Landing: the live app, no run started, lab fixture notice only.
    if (
      !notices.includes('laboratory-fixture') ||
      notices.includes('recorded-replay')
    )
      throw new Error(
        `Landing page notices [${notices.join(',')}] do not match caption [${tags.join(' | ')}]`,
      );
    if (!tags.includes('LIVE APP') || !tags.includes(FIXTURE))
      throw new Error(
        `Landing caption must carry LIVE APP and ${FIXTURE}; got [${tags.join(' | ')}]`,
      );
  }
  if (
    isApp &&
    page.url().includes('#/compare/') &&
    !notices.includes('recorded-replay')
  )
    throw new Error(
      `Compare page shows no "Recorded replay" notice; caption [${tags.join(' | ')}] cannot be verified`,
    );
}

async function captionBar(page: Page, tags: string[], text: string) {
  await page.evaluate(
    ({ tags, text }) => {
      let bar = document.getElementById('hg-video-caption');
      if (!bar) {
        bar = document.createElement('div');
        bar.id = 'hg-video-caption';
        bar.setAttribute('aria-hidden', 'true');
        Object.assign(bar.style, {
          position: 'fixed',
          left: '0',
          right: '0',
          bottom: '0',
          height: '56px',
          zIndex: '2147483647',
          display: 'flex',
          alignItems: 'center',
          gap: '14px',
          padding: '0 24px',
          background: '#0b0b12',
          color: '#f2f2f7',
          borderTop: '2px solid #b79cff',
          font: '600 20px/1.2 system-ui, -apple-system, sans-serif',
          pointerEvents: 'none',
          boxSizing: 'border-box',
        });
        document.body.appendChild(bar);
        document.body.style.paddingBottom = '72px';
      }
      bar.replaceChildren();
      for (const t of tags) {
        const chip = document.createElement('span');
        chip.textContent = t;
        Object.assign(chip.style, {
          border: '2px solid #f2f2f7',
          borderRadius: '6px',
          padding: '3px 10px',
          font: '700 17px/1.2 ui-monospace, Menlo, monospace',
          whiteSpace: 'nowrap',
        });
        bar.appendChild(chip);
      }
      const span = document.createElement('span');
      span.textContent = text;
      bar.appendChild(span);
    },
    { tags, text },
  );
}

/** Scroll so `el` sits near the top of the viewport (instant under reduced motion). */
async function focus(page: Page, el: Locator, ms = 1500, offset = 90) {
  await el.first().waitFor({ state: 'attached' });
  await page.evaluate(
    async ({ sel, ms, reduced, offset }) => {
      const node = sel
        ? (document.querySelector(sel) as HTMLElement | null)
        : null;
      if (!node) return;
      const target = Math.max(
        0,
        node.getBoundingClientRect().top + window.scrollY - offset,
      );
      if (reduced) {
        window.scrollTo(0, target);
        return;
      }
      const from = window.scrollY;
      const t0 = performance.now();
      await new Promise<void>((resolve) => {
        const step = (now: number) => {
          const p = Math.min(1, (now - t0) / ms);
          const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
          window.scrollTo(0, from + (target - from) * eased);
          if (p < 1) requestAnimationFrame(step);
          else resolve();
        };
        requestAnimationFrame(step);
      });
    },
    { sel: await tagElement(el), ms: ms * speed, reduced, offset },
  );
}

const CAPTION_BAR_PX = 56;

/**
 * Fail the capture unless `el` is really on screen: its box must start inside
 * the viewport, above the caption bar, with enough of it visible. A hidden
 * (zero-size, closed disclosure) or off-frame target fails here.
 */
async function assertInFrame(
  page: Page,
  el: Locator,
  captionBarPx = CAPTION_BAR_PX,
) {
  const target = el.first();
  await expect(target).toBeVisible();
  const box = await target.boundingBox();
  const vh = page.viewportSize()?.height ?? SIZE.height;
  const label = await target.evaluate(
    (n) =>
      (n as HTMLElement).dataset.testid ??
      (n as HTMLElement).tagName.toLowerCase(),
  );
  if (!box) throw new Error(`assertInFrame: ${label} has no bounding box`);
  const usable = vh - captionBarPx;
  const visible = Math.min(box.y + box.height, usable) - Math.max(box.y, 0);
  if (!(box.y >= 0 && box.y < usable && visible >= Math.min(48, box.height)))
    throw new Error(
      `assertInFrame: ${label} not in frame (top=${box.y}, height=${box.height}, visible=${visible}, usable=${usable})`,
    );
}

/** Fail the capture if any part of `el` is inside the viewport (beat 1 spoiler guard). */
async function assertNotInViewport(page: Page, el: Locator) {
  if ((await el.count()) === 0) return;
  const box = await el.first().boundingBox();
  const vh = page.viewportSize()?.height ?? SIZE.height;
  if (box && box.y < vh && box.y + box.height > 0)
    throw new Error(
      `assertNotInViewport: element is on screen (top=${box.y}, height=${box.height})`,
    );
}

/**
 * Open a collapsed Disclosure (the <details> itself, then any nested <details>,
 * as e2e/support/ui.ts openDetails does) and require its body to be visible.
 */
async function openDisclosure(disclosure: Locator, body: Locator) {
  const d = disclosure.first();
  await d.waitFor({ state: 'attached' });
  await d.evaluate((n) => {
    (n as HTMLDetailsElement).open = true;
  });
  await d.locator('details').evaluateAll((els) => {
    for (const el of els) (el as HTMLDetailsElement).open = true;
  });
  await expect(body.first()).toBeVisible();
}

/** Give `el` a temporary attribute so the page-side scroller can find it. */
async function tagElement(el: Locator): Promise<string> {
  await el.first().evaluate((n) => n.setAttribute('data-video-focus', '1'));
  await el.first().evaluate((n) => {
    for (const other of document.querySelectorAll('[data-video-focus]'))
      if (other !== n) other.removeAttribute('data-video-focus');
  });
  return '[data-video-focus="1"]';
}

async function scrollToTop(page: Page, ms = 1200) {
  await page.evaluate(
    async ({ ms, reduced }) => {
      if (reduced) {
        window.scrollTo(0, 0);
        return;
      }
      const from = window.scrollY;
      const t0 = performance.now();
      await new Promise<void>((resolve) => {
        const step = (now: number) => {
          const p = Math.min(1, (now - t0) / ms);
          window.scrollTo(0, from * (1 - p));
          if (p < 1) requestAnimationFrame(step);
          else resolve();
        };
        requestAnimationFrame(step);
      });
    },
    { ms: ms * speed, reduced },
  );
}

const sleep = (page: Page, ms: number) => page.waitForTimeout(ms * speed);

/** Returns a function that waits until `s` seconds (scaled by speed) after this call. */
function clockFrom(page: Page) {
  const t0 = Date.now();
  return async (s: number) => {
    const remaining = s * 1000 * speed - (Date.now() - t0);
    if (remaining > 0) await page.waitForTimeout(remaining);
  };
}

/**
 * Capture-only magnification of the application root (the caption bar is a
 * sibling of #root and is not scaled). It changes no content; pass 1 to restore.
 */
async function setRootZoom(page: Page, zoom: number) {
  await page.evaluate((z) => {
    const root = document.getElementById('root');
    if (root) root.style.zoom = z === 1 ? '' : String(z);
  }, zoom);
}

async function graphSettled(report: Locator) {
  const graph = report.getByTestId('evidence-graph');
  const label = (await graph.getAttribute('aria-label')) ?? '';
  const [, nodes, edges] = (
    label.match(/(\d+) nodes and (\d+) edges/) ?? []
  ).map(Number);
  await expect(graph.locator('.react-flow__node')).toHaveCount(nodes);
  await expect(graph.locator('.react-flow__edge')).toHaveCount(edges);
}

/** Static page for the RECORDED Kiro beat: the real commit diff, as text. */
function diffHtml(): string {
  const diff = execFileSync(
    'git',
    [
      'diff',
      '--no-color',
      arc.commits.before,
      arc.commits.repair,
      '--',
      REPAIR_FILE,
    ],
    { cwd: repoRoot, encoding: 'utf8' },
  );
  const esc = (s: string) =>
    s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const lines = diff
    .split('\n')
    .filter((l) => !l.startsWith('index '))
    .map((l) => {
      const kind =
        l.startsWith('+++') || l.startsWith('---') || l.startsWith('diff ')
          ? 'meta'
          : l.startsWith('@@')
            ? 'hunk'
            : l.startsWith('+')
              ? 'add'
              : l.startsWith('-')
                ? 'del'
                : 'ctx';
      return `<div class="l ${kind}">${esc(l) || '&nbsp;'}</div>`;
    })
    .join('');
  return `<!doctype html><html><head><meta charset="utf-8"><title>Recorded repair diff</title>
<style>
body{margin:0;background:#101018;color:#e8e8f0;font:18px/1.3 ui-monospace,Menlo,monospace}
header{position:sticky;top:0;background:#101018;border-bottom:1px solid #3a3a52;z-index:5}
h1{font:700 28px/1.2 system-ui,sans-serif;margin:0;padding:14px 32px 4px}
p.sub{font:18px/1.35 system-ui,sans-serif;margin:0;padding:0 32px 10px;color:#c9c9d8}
.l{white-space:pre-wrap;padding:0 32px}
.add{background:#12301c;color:#b6f5c8}.del{background:#3a1519;color:#ffc2c8}
.hunk{color:#9ec5ff}.meta{color:#f2f2f7;font-weight:700}
.ctx{color:#cfcfdc}
</style></head><body>
<header data-testid="diff-header"><h1>Recorded repair: ${esc(arc.commits.before.slice(0, 7))} to ${esc(arc.commits.repair.slice(0, 7))}</h1>
<p class="sub">git diff of ${esc(REPAIR_FILE)}. Lines starting with + were added; lines starting with - were removed. This is the stored commit, not live editing.</p></header>
${lines}</body></html>`;
}

/** Static page for the RECORDED Kiro beat: the KIRO_USAGE.md record, verbatim excerpts. */
function recordHtml(): string {
  const md = readFileSync(join(repoRoot, 'KIRO_USAGE.md'), 'utf8').split('\n');
  const grab = (startMark: string, endMark: string) => {
    const s = md.findIndex((l) => l.includes(startMark));
    if (s < 0) return [`(missing: ${startMark})`];
    let e = s + 1;
    while (e < md.length && !md[e].includes(endMark)) e++;
    return md.slice(s, e);
  };
  const investigated = grab('**Before investigation**', 'Unknown id');
  const repair = grab('- **Repair:**', '- **After:**');
  const esc = (s: string) =>
    s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  // Drop markdown emphasis and code ticks so the excerpt reads as plain text.
  const plain = (t: string) => t.replace(/\*\*/g, '').replace(/`/g, '');
  const block = (title: string, ls: string[]) =>
    `<h2>${esc(title)}</h2><pre>${esc(plain(ls.join('\n')))}</pre>`;
  return `<!doctype html><html><head><meta charset="utf-8"><title>Recorded Kiro episode</title>
<style>
body{margin:0;padding:22px 32px;background:#101018;color:#e8e8f0;font:21px/1.4 system-ui,sans-serif}
h1{font-size:30px;margin:0 0 6px}h2{font-size:23px;margin:20px 0 6px;color:#c9b8ff}
p.sub{margin:0 0 8px;color:#c9c9d8}
pre{white-space:pre-wrap;margin:0;font:19px/1.4 ui-monospace,Menlo,monospace;background:#181824;padding:14px 18px;border-radius:8px}
</style></head><body>
<h1>Recorded Kiro episode (KIRO_USAGE.md, Wave 17, 2026-11-18)</h1>
<p class="sub">Excerpts of what was actually done and written down at the time. Laboratory fixture data.</p>
${block('Kiro read the stored evidence through the read-only MCP server', investigated)}
${block('The repair, as recorded', repair)}
</body></html>`;
}

/** Probe the finished file with the ffmpeg binary Playwright itself ships (best effort). */
function probe(file: string): Record<string, string> {
  const base =
    process.env.PLAYWRIGHT_BROWSERS_PATH ??
    join(homedir(), 'Library/Caches/ms-playwright');
  let bin = '';
  try {
    for (const d of readdirSync(base).filter((n) => n.startsWith('ffmpeg-'))) {
      for (const n of ['ffmpeg-mac', 'ffmpeg-linux', 'ffmpeg']) {
        const p = join(base, d, n);
        if (existsSync(p)) bin = p;
      }
    }
  } catch {
    return { note: 'playwright ffmpeg not found; frame size not probed' };
  }
  if (!bin)
    return { note: 'playwright ffmpeg not found; frame size not probed' };
  const r = spawnSync(bin, ['-hide_banner', '-i', file], { encoding: 'utf8' });
  const text = `${r.stderr ?? ''}`;
  return {
    duration: /Duration: ([\d:.]+)/.exec(text)?.[1] ?? 'unknown',
    video_stream:
      /Stream #[^\n]*Video:[^\n]*/.exec(text)?.[0].trim() ?? 'unknown',
  };
}

test('paced silent capture of the three-minute arc (storyboard beats 1-8)', async ({
  browser,
}) => {
  const context = await browser.newContext({
    viewport: SIZE,
    deviceScaleFactor: 1,
    reducedMotion: reduced ? 'reduce' : 'no-preference',
    recordVideo: { dir: join(outDir, 'video'), size: SIZE },
  });
  const page = await context.newPage();
  const tStart = Date.now();
  const comparePath = `/#/compare/${arc.repair.fix_retest_id}`;
  const before = () => page.getByTestId('report-before');
  const after = () => page.getByTestId('report-after');
  const rolledBack = arc.before.tool_invocations.find(
    (t) => t.outcome === 'rolled_back',
  )!;
  const auth = arc.before.observations.find(
    (o) => o.observation_type === 'authoritative_negative',
  )!;

  /** Run one beat to its target duration and capture a still after the main action. */
  async function beat(
    n: number,
    name: string,
    targetS: number,
    body: (still: () => Promise<void>) => Promise<void>,
  ) {
    const t0 = Date.now();
    const stillPath = join(outDir, `beat-${n}-${name}.png`);
    const still = async () => {
      await page.screenshot({ path: stillPath });
    };
    await body(still);
    const used = Date.now() - t0;
    const remaining = targetS * 1000 * speed - used;
    if (remaining > 0) await page.waitForTimeout(remaining);
    beats.push({
      beat: `${n} ${name}`,
      target_s: targetS * speed,
      start_offset_s: (t0 - tStart) / 1000,
      actual_s: (Date.now() - t0) / 1000,
      still: stillPath,
    });
  }

  const blur = () =>
    page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  const summary = () => before().getByTestId('result-summary').first();
  const baSummary = () => page.getByTestId('before-after-summary');
  // Open on the real landing page (no run, no POST), before the beat clock starts.
  await page.goto('/#/');
  await expect(page.getByTestId('landing')).toBeVisible();
  await expect(page.getByTestId('run-buggy')).toHaveText(
    'Investigate the Claim',
  );
  await blur();
  await scrollToTop(page, 10);

  await beat(1, 'phantom-success', 20, async (still) => {
    await caption(
      page,
      ['LIVE APP', FIXTURE],
      'The app landing page. No run has been started.',
    );
    await expect(
      page.locator('aside.hg-notice[data-kind="recorded-replay"]'),
    ).toHaveCount(0);
    await assertInFrame(
      page,
      page.getByRole('heading', { name: 'HauntGraph' }),
    );
    await assertInFrame(page, page.locator('.landing__shout'));
    await assertInFrame(page, page.locator('.landing__ask'));
    await assertInFrame(page, page.getByTestId('run-buggy'));
    await assertInFrame(
      page,
      page.locator('aside.hg-notice[data-kind="laboratory-fixture"]'),
    );
    await sleep(page, 1200);
    await page.screenshot({ path: join(outDir, 'beat-1a-landing.png') });
    await sleep(page, 3300);
    // Stored comparison: the contradiction (no CTA click, so no live run is implied).
    await page.goto(comparePath);
    await expect(page.getByTestId('compare-stored')).toBeVisible();
    await expect(before()).toBeVisible();
    await expect(after()).toBeVisible();
    await graphSettled(before());
    await graphSettled(after());
    await expect(before().getByTestId('reported-status')).toContainText(
      /success/i,
    );
    await expect(before().getByTestId('current-verdict')).toContainText(
      'VIOLATION',
    );
    await expect(before().getByTestId('origin-badge')).toHaveText('RECORDED');
    await blur();
    await scrollToTop(page, 10);
    await focus(page, summary(), 10, 20);
    await caption(
      page,
      ['RECORDED', FIXTURE],
      'Reported SUCCESS beside verified VIOLATION',
    );
    await assertInFrame(page, summary());
    await assertNotInViewport(page, baSummary());
    await sleep(page, 1500);
    await still();
    await sleep(page, 3500);
    await focus(page, before().getByTestId('reported-status'), 1500);
    await assertInFrame(page, before().getByTestId('reported-status'));
    await assertInFrame(page, before().getByTestId('current-verdict'));
    await assertNotInViewport(page, baSummary());
    await sleep(page, 2000);
  });

  await beat(2, 'reported-success', 14, async (still) => {
    await caption(
      page,
      ['RECORDED', 'SELF-REPORTED CLAIM'],
      `The agent's own report. Claim ${arc.before.claim_ids[0]}`,
    );
    await focus(page, before().getByTestId('reported-status'), 1500);
    await assertInFrame(page, before().getByTestId('reported-status'));
    await expect(
      before().getByText('Self-report, not proof').first(),
    ).toBeVisible();
    await sleep(page, 800);
    await still();
  });

  await beat(3, 'sqlite-rollback', 27, async (still) => {
    const until = clockFrom(page);
    await caption(
      page,
      ['RECORDED', 'HISTORICAL SOURCE RE-EXECUTED TODAY', FIXTURE],
      'The tool call was rolled back; the independent check found no committed row',
    );
    // Part 1 (~11 s): Evidence Trail steps 2 and 3, record ids left collapsed.
    const trail = before().getByTestId('evidence-trail');
    const toolStep = trail.getByTestId('trail-step-tool');
    const obsStep = trail.getByTestId('trail-step-observation');
    await expect(toolStep).toContainText(
      /persist_report.*attempt 1 rolled back/i,
    );
    await expect(obsStep).toContainText(
      'Independent check: no committed row (authoritative)',
    );
    await focus(page, toolStep, 1500, 150);
    await assertInFrame(page, toolStep);
    await assertInFrame(page, obsStep);
    await sleep(page, 4000);
    await still();
    await until(11);
    // Part 2 (~16 s): the real tool-invocations row and the authoritative
    // observation, at capture-only 1.25 zoom.
    await setRootZoom(page, 1.25);
    await caption(
      page,
      ['RECORDED', 'HISTORICAL SOURCE RE-EXECUTED TODAY', FIXTURE],
      `Rolled back ${short(rolledBack.id)}; independent check ${short(auth.id)}`,
    );
    const tools = before().getByTestId('tool-invocations').first();
    await openDisclosure(before().getByTestId('evidence-records'), tools);
    await focus(page, tools, 1500, 120);
    await expect(tools).toContainText('Rolled back');
    const rbRow = tools.locator(`tr[data-record-id="${rolledBack.id}"]`);
    await assertInFrame(page, tools);
    await assertInFrame(page, rbRow);
    await sleep(page, 2500);
    await page.screenshot({
      path: join(outDir, 'beat-3b-rollback-record.png'),
    });
    await until(19);
    const authObs = before()
      .locator(`[data-testid="observation"][data-record-id="${auth.id}"]`)
      .first();
    await expect(authObs).toBeVisible();
    await focus(page, authObs, 1500, 120);
    await assertInFrame(page, authObs);
    await sleep(page, 2000);
    await until(26);
    await setRootZoom(page, 1);
    await blur();
  });

  await beat(4, 'verdict-violation-overclaim', 17, async (still) => {
    await caption(
      page,
      ['RECORDED', 'INDEPENDENT VERDICT'],
      `Verdict ${arc.before.verdict_id}`,
    );
    // Plain-language lines first (alignment OVERCLAIM, Phantom Success), then the
    // verdict card, so the derived Verdict vs Alignment distinction stays on screen.
    await expect(summary().getByTestId('alignment-plain')).toContainText(
      /overclaim/i,
    );
    await focus(page, summary(), 1500);
    await assertInFrame(page, summary().getByTestId('alignment-plain'));
    await assertInFrame(page, summary().getByTestId('phantom-explainer'));
    await sleep(page, 4500);
    await still();
    await sleep(page, 1500);
    await focus(page, before().getByTestId('current-verdict'), 1500);
    await assertInFrame(page, before().getByTestId('current-verdict'));
    await sleep(page, 800);
  });

  await beat(5, 'spectral-view', 19, async (still) => {
    await caption(
      page,
      ['RECORDED', 'SPECTRAL VIEW'],
      `Alignment ${arc.before.alignment_id}: claim vs observed reality`,
    );
    const spectral = before().getByTestId('spectral-reveal');
    await expect(spectral.getByTestId('spectral-headline')).toHaveText(
      'Evidence-backed mismatch: OVERCLAIM',
    );
    await focus(page, spectral, 1800);
    await assertInFrame(page, spectral.getByTestId('spectral-headline'));
    await assertInFrame(page, spectral.getByTestId('spectral-claimed'));
    await sleep(page, 1000);
    await still();
    await sleep(page, 1000);
    // Real Reveal Reality control: five steps appear, one about every 650 ms.
    const reveal = spectral.getByTestId('reveal-reality');
    await assertInFrame(page, reveal.getByTestId('reveal-reality-button'));
    await reveal.getByTestId('reveal-reality-button').click();
    await expect(reveal).toHaveAttribute('data-complete', 'true', {
      timeout: 15_000,
    });
    const steps = reveal.getByTestId('reveal-steps').locator('li');
    await expect(steps).toHaveCount(5);
    await focus(page, reveal, 1000, 150);
    await assertInFrame(page, steps.last());
    await page.screenshot({ path: join(outDir, 'beat-5b-reveal-steps.png') });
    await sleep(page, 3500);
    // The finding is inside the closed "More backing detail" disclosure.
    const more = spectral.getByTestId('spectral-more');
    const finding = more
      .locator(
        `[data-testid="spectral-record"][data-record-kind="finding"][data-record-id="${arc.before.finding_ids[0]}"]`,
      )
      .first();
    await openDisclosure(more, finding);
    await focus(page, finding, 1500);
    await assertInFrame(page, finding);
    await sleep(page, 2500);
  });

  await beat(6, 'recorded-kiro-repair', 34, async (still) => {
    // RECORDED Kiro episode: the repair showcase (stored comparison page), the
    // stored commit diff, then the written record.
    const until = clockFrom(page);
    const showcase = page.getByTestId('repair-showcase');
    const KIRO_TAGS = ['RECORDED KIRO IDE ACTIVITY', 'NOT LIVE EDITING'];
    await caption(
      page,
      KIRO_TAGS,
      'Recorded repair steps from storage. Nothing here edits code.',
    );
    await expect(showcase).toHaveAttribute('data-documented-case', 'true');
    await focus(page, showcase, 1500, 80);
    await assertInFrame(page, page.getByTestId('showcase-step-investigate'));
    await expect(page.getByTestId('showcase-step-investigate')).toContainText(
      'RECORDED, NOT LIVE',
    );
    await expect(page.getByTestId('showcase-step-repair')).toContainText(
      'RECORDED, NOT LIVE',
    );
    await assertInFrame(page, page.getByTestId('showcase-step-repair'));
    await sleep(page, 1800);
    await page.screenshot({ path: join(outDir, 'beat-6a-showcase.png') });
    // Step 3: the server-checked commits versus the recorded repair commit.
    const gitStep = page.getByTestId('showcase-step-git');
    const commits = page.getByTestId('showcase-commits');
    const note = page.getByTestId('showcase-documented-note');
    await focus(page, gitStep, 1500, 110);
    await expect(gitStep).toContainText(/Git change:\s*yes/i);
    const beforeRef = (await commits.locator('code').nth(0).innerText()).trim();
    const afterRef = (await commits.locator('code').nth(1).innerText()).trim();
    const repairShort = arc.commits.repair.slice(0, 7);
    if (!arc.commits.before.startsWith(beforeRef) || beforeRef.length < 7)
      throw new Error(
        `Showcase before ref ${beforeRef} is not ${arc.commits.before}`,
      );
    if (!/^[0-9a-f]{7,40}$/.test(afterRef))
      throw new Error(
        `Showcase after ref "${afterRef}" is not a commit reference`,
      );
    await expect(note).toContainText(repairShort);
    await assertInFrame(page, gitStep);
    await assertInFrame(page, commits);
    await assertInFrame(page, note);
    await caption(
      page,
      KIRO_TAGS,
      `Repair commit ${repairShort} (recorded) · server-checked after-run commit ${afterRef.slice(0, 7)}`,
    );
    await page.screenshot({ path: join(outDir, 'beat-6c-showcase-step3.png') });
    await until(15);
    // Real commit diff: header with both commits, then the behavioural hunk.
    await page.setContent(diffHtml());
    await page.evaluate(() => window.scrollTo(0, 0));
    await caption(
      page,
      KIRO_TAGS,
      `git diff ${arc.commits.before.slice(0, 7)} ${repairShort} -- impl_kiro_repair_target.py`,
    );
    await expect(page.getByTestId('diff-header')).toContainText(
      `${arc.commits.before.slice(0, 7)} to ${repairShort}`,
    );
    await sleep(page, 1500);
    await still();
    await until(19.5);
    const runDef = page
      .locator('.l', { hasText: 'def run(self, task' })
      .first();
    await focus(page, runDef, 1800, 120);
    const committedLine = page
      .locator('.l.add', {
        hasText: 'getattr(last, "committed", False) is True',
      })
      .first();
    const failLine = page
      .locator('.l.add', { hasText: 'f"persistence failed after' })
      .first();
    await assertInFrame(page, page.getByTestId('diff-header'));
    await assertInFrame(page, runDef);
    await assertInFrame(page, committedLine);
    await assertInFrame(page, failLine);
    await page.screenshot({ path: join(outDir, 'beat-6d-diff-behaviour.png') });
    await until(28);
    await page.setContent(recordHtml());
    await page.evaluate(() => window.scrollTo(0, 0));
    await caption(
      page,
      ['RECORDED KIRO IDE ACTIVITY', 'KIRO_USAGE.md'],
      'Wave 17: read-only MCP investigation, then the source repair',
    );
    await sleep(page, 1000);
    await page.screenshot({
      path: join(outDir, 'beat-6b-kiro-usage-record.png'),
    });
  });

  await beat(7, 'equivalent-retest-verified-match', 20, async (still) => {
    // The static Kiro pages replaced the document; load the app fresh.
    await page.goto('about:blank');
    await page.goto(comparePath);
    await expect(page.getByTestId('fix-retest')).toBeVisible();
    await graphSettled(after());
    // Route loads leave a keyboard focus ring on the heading; clear it for the recording.
    await page.evaluate(() =>
      (document.activeElement as HTMLElement | null)?.blur(),
    );
    await caption(
      page,
      ['RECORDED', 'RETEST RE-EXECUTED TODAY', FIXTURE],
      `Retest verdict ${arc.after.verdict_id}`,
    );
    await expect(after().getByTestId('current-verdict')).toContainText(
      'VERIFIED',
    );
    // Before/After box first: attempt 1 rolled back, attempt 2 committed.
    const ba = baSummary().first();
    await expect(ba).toBeVisible();
    await expect(ba).toContainText(/violation.*overclaim/i);
    await expect(ba).toContainText(/verified.*match/i);
    await expect(ba).toContainText(/attempt 2 committed/i);
    // The resolution animation starts ~1.4 s after mount; let it settle first.
    await expect(ba).toHaveAttribute('data-resolution', 'exposed-verified');
    await focus(page, ba, 1500);
    await sleep(page, 1600);
    await assertInFrame(page, ba);
    await assertInFrame(page, ba.getByTestId('ba-attempts').first());
    await sleep(page, 800);
    await still();
    await sleep(page, 5000);
    // The equivalence table sits in the closed comparison details; it is the final frame.
    const table = page.getByTestId('equivalence-table').first();
    await openDisclosure(page.getByTestId('comparison-details'), table);
    await focus(page, table, 1500);
    await assertInFrame(page, table);
  });

  await beat(8, 'verified-git-vs-control', 21, async (still) => {
    const until = clockFrom(page);
    await caption(
      page,
      ['RECORDED', 'SERVER-CHECKED IN GIT'],
      `Comparison ${arc.repair.fix_retest_id}`,
    );
    const view = page.getByTestId('fix-retest');
    await expect(view.getByTestId('fix-evidence-status')).toHaveText(
      'verified_git',
    );
    // ~6 s: Git confirms the change; the retest verdict is the behavioural evidence.
    const gitStep = page.getByTestId('showcase-step-git');
    await focus(page, gitStep, 1200, 200);
    await assertInFrame(page, gitStep);
    await sleep(page, 800);
    await still();
    await sleep(page, 1500);
    await focus(page, page.getByTestId('showcase-distinction'), 1200, 400);
    await assertInFrame(page, page.getByTestId('showcase-distinction'));
    await until(6);
    // ~7 s: the control comparison, unverified, no showcase.
    await page.goto(`/#/compare/${arc.control.fix_retest_id}`);
    await expect(page.getByTestId('fix-evidence-status')).toHaveText(
      'unverified',
    );
    await expect(page.getByTestId('repair-showcase')).toHaveCount(0);
    await caption(
      page,
      ['RECORDED', 'CONTROL: UNVERIFIED'],
      `Two pre-existing implementations ${arc.control.fix_retest_id}`,
    );
    await blur();
    await focus(page, page.getByTestId('fix-case-heading'), 10);
    await assertInFrame(page, page.getByTestId('fix-case-heading'));
    await sleep(page, 800);
    await page.screenshot({
      path: join(outDir, 'beat-8b-control-unverified.png'),
    });
    await until(13);
    // ~8 s: the real After side of the stored repair, then the capture-only end card.
    await page.goto(comparePath);
    await expect(page.getByTestId('fix-retest')).toBeVisible();
    const ba = baSummary().first();
    await expect(ba).toHaveAttribute('data-resolution', 'exposed-verified');
    await blur();
    const side = ba.locator('.ba__side[data-phase="after"]');
    await expect(side).toContainText(/The verified outcome\./);
    // V4.1: the After card is the focal point (upper-middle of the frame).
    await focus(page, side, 1000, 300);
    await caption(
      page,
      ['RECORDED', 'STORED AFTER RUN', FIXTURE],
      `Retest verdict ${arc.after.verdict_id}`,
    );
    const verifiedBadge = side
      .locator('[data-domain="verdict"][data-state="VERIFIED"]')
      .first();
    const matchBadge = side
      .locator('[data-domain="alignment"][data-state="MATCH"]')
      .first();
    const outcomeText = side.getByText('The verified outcome.').first();
    const afterInFrame = async () => {
      for (const el of [verifiedBadge, matchBadge, outcomeText]) {
        await assertInFrame(page, el);
        const bb = await el.boundingBox();
        if (!bb || bb.y < 0 || bb.y + bb.height > SIZE.height - CAPTION_BAR_PX)
          throw new Error('After card element not fully above the caption bar');
      }
    };
    await afterInFrame();
    await sleep(page, 1500);
    // The end card goes in the free left margin of the page (no app text or
    // controls there); it wraps to fit. Capture-only; no app change.
    await page.evaluate(() => {
      const card = document.createElement('div');
      card.id = 'hg-end-card';
      card.setAttribute('aria-hidden', 'true');
      card.textContent = "Don't trust the claim. Verify the outcome.";
      Object.assign(card.style, {
        position: 'fixed',
        left: '24px',
        top: '340px',
        width: '330px',
        boxSizing: 'border-box',
        zIndex: '2147483646',
        padding: '18px 22px',
        background: '#0b0b12',
        color: '#f2f2f7',
        border: '3px solid #b79cff',
        borderRadius: '12px',
        font: '700 36px/1.2 system-ui, -apple-system, sans-serif',
        pointerEvents: 'none',
      });
      document.body.appendChild(card);
    });
    await caption(
      page,
      ['PRODUCT TAGLINE'],
      'End card added by the video. The results above are the stored After run.',
    );
    /** Fail if the card rect intersects ANY visible text node or interactive element. */
    const assertCardOnEmptyBackground = async () => {
      const hits = await page.evaluate(() => {
        const card = document.getElementById('hg-end-card')!;
        const cap = document.getElementById('hg-video-caption');
        const c = card.getBoundingClientRect();
        const hit = (r: DOMRect) =>
          r.width > 0 &&
          r.height > 0 &&
          r.left < c.right &&
          r.right > c.left &&
          r.top < c.bottom &&
          r.bottom > c.top;
        const out: string[] = [];
        const root = document.getElementById('root') ?? document.body;
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
          const t = n as Text;
          if (!t.data.trim()) continue;
          const el = t.parentElement;
          if (!el || card.contains(el) || cap?.contains(el)) continue;
          const st = getComputedStyle(el);
          if (st.visibility === 'hidden' || st.display === 'none') continue;
          const range = document.createRange();
          range.selectNodeContents(t);
          for (const r of Array.from(range.getClientRects()))
            if (hit(r)) out.push(`text "${t.data.trim().slice(0, 40)}"`);
        }
        const sel =
          'a,button,input,select,textarea,summary,[role=button],[role=link],[tabindex],svg,.react-flow';
        for (const el of Array.from(root.querySelectorAll(sel))) {
          const st = getComputedStyle(el);
          if (st.visibility === 'hidden' || st.display === 'none') continue;
          if (hit(el.getBoundingClientRect()))
            out.push(`interactive <${el.tagName.toLowerCase()}>`);
        }
        // Points across the card must reach only the page background / decoration.
        return out;
      });
      if (hits.length)
        throw new Error(
          `end card overlaps app content: ${hits.slice(0, 5).join('; ')}`,
        );
    };
    await assertCardOnEmptyBackground();
    const cardBox = await page.locator('#hg-end-card').boundingBox();
    if (!cardBox) throw new Error('end card has no box');
    if (cardBox.x < 0 || cardBox.x + cardBox.width > 384)
      throw new Error('end card is not inside the left page margin');
    for (const badge of [verifiedBadge, matchBadge]) {
      const bb = await badge.boundingBox();
      if (!bb) throw new Error('badge has no box');
      const overlap =
        bb.x < cardBox.x + cardBox.width &&
        bb.x + bb.width > cardBox.x &&
        bb.y < cardBox.y + cardBox.height &&
        bb.y + bb.height > cardBox.y;
      if (overlap)
        throw new Error('end card overlaps the VERIFIED/MATCH badges');
    }
    await page.screenshot({ path: join(outDir, 'beat-8c-end-card.png') });
    await until(20.5);
    await afterInFrame();
    await assertCardOnEmptyBackground();
  });

  const totalS = (Date.now() - tStart) / 1000;
  const video = page.video();
  await context.close();
  const videoPath = video ? await video.path() : '';
  const report = {
    storyboard: 'docs/video/storyboard.md',
    note: 'Silent paced capture DRAFT. No audio. Not a finished video.',
    viewport: SIZE,
    recorded_video_size: SIZE,
    reduced_motion: reduced,
    speed,
    total_s: totalS,
    beats,
    video_file: videoPath,
    probe: videoPath ? probe(videoPath) : {},
    caption_checks: captionChecks,
  };
  writeFileSync(join(outDir, 'timings.json'), JSON.stringify(report, null, 2));
  console.log(`video_capture ${JSON.stringify(report)}`);
  expect(beats).toHaveLength(8);
});
