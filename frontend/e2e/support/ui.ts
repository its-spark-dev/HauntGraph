import type { Locator, Page } from '@playwright/test';

/**
 * Open every collapsed `<details>` inside `scope`. The investigation page
 * keeps detail sections (evidence records, findings, history, relationships,
 * exact timestamps) collapsed by default; tests that assert on those records
 * open them first. A dedicated spec drives the disclosures by keyboard.
 */
export async function openDetails(scope: Locator | Page): Promise<void> {
  await scope.locator('details').evaluateAll((els) => {
    for (const el of els) (el as HTMLDetailsElement).open = true;
  });
}

/** Switch a report's evidence graph from the key path to the complete graph. */
export async function showCompleteGraph(report: Locator): Promise<void> {
  const toggle = report.getByTestId('graph-scope-toggle');
  if (
    (await toggle.count()) > 0 &&
    (await toggle.getAttribute('data-scope')) === 'key'
  ) {
    await toggle.click();
  }
}
