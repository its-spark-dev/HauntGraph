/**
 * Ambient ghosts (Task 20.3 identity pass): decoration only. They live in the
 * aria-hidden atmosphere layer, in the margins beyond the content column on
 * wide screens, never intercept input, and disappear under ?halloween=off.
 */
import { expect, test, type Page } from '@playwright/test';

const ghosts = (page: Page) => page.getByTestId('atmosphere-ghost');
const visibleCount = (page: Page) =>
  page.evaluate(
    () =>
      [...document.querySelectorAll('[data-testid="atmosphere-ghost"]')].filter(
        (el) => {
          const r = el.getBoundingClientRect();
          return getComputedStyle(el).display !== 'none' && r.width > 0;
        },
      ).length,
  );

test('ghost count by viewport: four from 1280px, none below', async ({
  page,
}) => {
  for (const [w, h, n] of [
    [1920, 1080, 4],
    [1440, 900, 4],
    [1280, 800, 4],
    [768, 1024, 0],
    [375, 800, 0],
  ] as const) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto('/');
    await expect(page.getByTestId('run-buggy')).toBeVisible();
    expect(await visibleCount(page), `${w}px`).toBe(n);
  }
});

test('ghosts are decorative, unfocusable, pointer-transparent and sit in the margins', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByTestId('run-buggy')).toBeVisible();
  const info = await page.evaluate(() => {
    const col = 36 * 16; // 72rem content column, half-width
    const mid = window.innerWidth / 2;
    return [
      ...document.querySelectorAll('[data-testid="atmosphere-ghost"]'),
    ].map((el) => {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      return {
        hidden: el.getAttribute('aria-hidden'),
        tabindex: el.getAttribute('tabindex'),
        pe: cs.pointerEvents,
        layer: !!el.closest('.hg-atmosphere[aria-hidden="true"]'),
        z: getComputedStyle(el.closest('.hg-atmosphere')!).zIndex,
        inMargin: r.right <= mid - col + 1 || r.left >= mid + col - 1,
        w: r.width,
        opacity: cs.opacity,
      };
    });
  });
  expect(info).toHaveLength(4);
  for (const g of info) {
    expect(g.hidden).toBe('true');
    expect(g.tabindex).toBeNull();
    expect(g.pe).toBe('none');
    expect(g.layer).toBe(true);
    expect(Number(g.z)).toBeLessThan(0);
    expect(g.inMargin).toBe(true);
    expect(g.w).toBeGreaterThanOrEqual(30);
    expect(g.w).toBeLessThanOrEqual(75);
    expect(Number(g.opacity)).toBeLessThanOrEqual(0.12);
  }
});

test('a control under a ghost still receives the click', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByTestId('run-buggy')).toBeVisible();
  const boxes = await ghosts(page).evaluateAll((els) =>
    els.map((el) => {
      const r = el.getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    }),
  );
  for (const [i, b] of boxes.entries()) {
    await page.evaluate(
      ({ x, y, i }) => {
        const btn = document.createElement('button');
        btn.id = `probe-${i}`;
        btn.textContent = 'probe';
        btn.style.cssText = `position:fixed;left:${x - 20}px;top:${y - 10}px;width:40px;height:20px;z-index:0;`;
        btn.addEventListener('click', () => btn.setAttribute('data-hit', '1'));
        document.body.appendChild(btn);
      },
      { ...b, i },
    );
    expect(
      await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.id, b),
    ).toBe(`probe-${i}`);
    await page.locator(`#probe-${i}`).click();
    await expect(page.locator(`#probe-${i}`)).toHaveAttribute('data-hit', '1');
  }
});

test('idle animations: ghosts drift by transform; no rAF loop', async ({
  page,
}) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __raf: number };
    w.__raf = 0;
    const orig = window.requestAnimationFrame.bind(window);
    window.requestAnimationFrame = (cb) => {
      w.__raf++;
      return orig(cb);
    };
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByTestId('run-buggy')).toBeVisible();
  await page.waitForTimeout(500);
  const before = await page.evaluate(
    () => (window as unknown as { __raf: number }).__raf,
  );
  await page.waitForTimeout(1500);
  const r = await page.evaluate(() => {
    const anims = document
      .getAnimations()
      .filter((a) => a.playState === 'running');
    return {
      raf: (window as unknown as { __raf: number }).__raf,
      ghost: anims.filter(
        (a) => (a as CSSAnimation).animationName === 'hg-ghost-float',
      ).length,
      total: anims.length,
    };
  });
  expect(r.ghost).toBe(4);
  expect(r.raf - before).toBe(0);
  console.log(`idle running animations: ${r.total} (ghosts ${r.ghost})`);
});

test('reduced motion: ghosts are static', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await expect(page.getByTestId('run-buggy')).toBeVisible();
  expect(await visibleCount(page)).toBe(4);
  const running = await page.evaluate(
    () =>
      document
        .getAnimations()
        .filter(
          (a) =>
            a.playState === 'running' &&
            (a as CSSAnimation).animationName === 'hg-ghost-float',
        ).length,
  );
  expect(running).toBe(0);
});

test('?halloween=off: no ghosts at all', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/?halloween=off');
  await expect(page.getByTestId('run-buggy')).toBeVisible();
  await expect(ghosts(page)).toHaveCount(0);
});
