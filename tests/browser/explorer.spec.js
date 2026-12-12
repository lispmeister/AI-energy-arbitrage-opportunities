const { test, expect } = require('@playwright/test');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { installLocalSite } = require('./serve-fixture');

test.beforeEach(async ({ page }) => installLocalSite(page));

const siteDir = path.resolve(__dirname, '../../site');
async function recordCount(page) {
  return page.evaluate(async () => (await (await fetch('data/sites.json')).json()).sites.length);
}
async function ready(page) {
  await page.goto('./');
  await page.waitForFunction(() => window.__ready === true);
}

 test('loads at the project subpath with dynamic coverage, table and local assets', async ({ page }) => {
  await ready(page);
  expect(new URL(page.url()).pathname).toBe('/AI-energy-arbitrage-opportunities/');
  await expect(page.locator('#hero-stats')).toContainText('source records');
  await expect(page.locator('#site-results .site-result')).toHaveCount(40);
  await expect(page.locator('#map-count')).toContainText('matching');
  await expect(page.locator('#candidate-head button[data-sort="retired_mw"]')).toBeVisible();
  await expect(page.locator('#bundle-grid .bcard').first()).toBeVisible();
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    const dimensions = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
    expect(dimensions.doc, `horizontal overflow at ${width}px`).toBeLessThanOrEqual(dimensions.client + 1);
  }
});

test('supports all-record accessible details, state selection, cohort filtering, empty and reset', async ({ page }) => {
  await ready(page);
  const initial = await page.locator('#result-summary').innerText();
  const total = await recordCount(page);
  expect(initial).toContain(`${total} matching records`);
  await page.locator('#results-more').click();
  await page.locator('#results-more').click();
  await page.locator('#results-more').click();
  await page.locator('#results-more').click();
  await expect(page.locator('#site-results .site-result')).toHaveCount(Math.min(total, 360));
  await page.locator('#f-state').selectOption('HI');
  await expect(page.locator('#map-count')).toContainText('matching');
  await expect(page.locator('#map-footnote')).toContainText(/Hawaii|valid map point|No matching records/);
  const mapLatitude = await page.evaluate(() => window.__map.getCenter().lat);
  expect(mapLatitude).toBeLessThan(30);
  await page.locator('#f-reset').click();
  await expect(page.locator('#result-summary')).toContainText(`${total} matching records`);
  await page.locator('#cohort-view button[data-cohort="watchlist"]').click();
  await expect(page.locator('#results-title')).toHaveText('Watchlist');
  await expect(page.locator('#f-basis')).toHaveValue('scheduled');
  await page.locator('#f-mwmin').fill('999999');
  await expect(page.locator('#site-results')).toContainText('No records match');
  await page.locator('#f-reset').click();
  await page.locator('#site-search').fill('Wabash River');
  await expect(page.locator('#site-results .site-result')).toHaveCount(1);
  await page.locator('#site-results summary').first().click();
  await expect(page.locator('#site-results')).toContainText('Confirmed closure year');
  await expect(page.locator('#site-results')).toContainText('Nearby operating / planned EIA IDs');
  await expect(page.locator('#capacity-strip')).toContainText('Retired-candidate nameplate');
});

test('keeps cohort records distinct and sortable with accessible controls', async ({ page }) => {
  await ready(page);
  const firstHeader = page.locator('#candidate-head th[aria-sort="descending"] button');
  await expect(firstHeader).toHaveAttribute('data-sort', 'retired_mw');
  await page.locator('#candidate-tabs [data-candidate="watchlist"]').click();
  await expect(page.locator('#candidate-count')).toContainText('qualifying records');
  const watchText = await page.locator('#candidate-body').innerText();
  expect(watchText).toContain('680 MW');
  await page.locator('#candidate-tabs [data-candidate="retired"]').click();
  await page.locator('#candidate-search').fill('ACE Cogeneration Facility');
  await expect(page.locator('#candidate-body')).toContainText('ACE Cogeneration Facility');
  await page.locator('#candidate-tabs [data-candidate="watchlist"]').click();
  await expect(page.locator('#candidate-body')).toBeEmpty();
  await page.locator('#candidate-search').fill('');
  await expect(page.locator('#candidate-body')).toContainText('Johnsonville');
  await page.locator('#candidate-tabs [data-candidate="retired"]').click();
  await page.locator('#candidate-search').fill('ACE Cogeneration Facility');
  await expect(page.locator('#candidate-body')).toContainText('ACE Cogeneration Facility');
  await page.locator('#candidate-search').fill('');
  await page.locator('#candidate-head button[data-sort="name"]').click();
  await expect(page.locator('#candidate-head th[aria-sort="ascending"] button')).toHaveAttribute('data-sort', 'name');
  const names = await page.locator('#candidate-body tr td:nth-child(2)').allTextContents();
  expect(names).toEqual([...names].sort((a,b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' })).slice(0, names.length));
  await expect(page.locator('#f-grade .chip').first()).toHaveAttribute('aria-pressed', /true|false/);
});

test('downloads match files served from this release', async ({ page }) => {
  await ready(page);
  const links = await page.locator('a[download]').evaluateAll(as => as.map(a => ({ href: a.getAttribute('href'), name: a.getAttribute('download') })));
  for (const item of links) {
    const link = page.locator(`a[download][href="${item.href}"]`);
    await expect(link).toHaveAttribute('download', '');
    const received = await page.evaluate(async href => {
      const response = await fetch(href);
      if (!response.ok) throw new Error(`${href} returned ${response.status}`);
      const digest = await crypto.subtle.digest('SHA-256', await response.arrayBuffer());
      return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
    }, item.href);
    const committed = fs.readFileSync(path.join(siteDir, item.href));
    expect(received).toBe(crypto.createHash('sha256').update(committed).digest('hex'));
  }
});

test('optional map and chart assets fail independently without hiding records or downloads', async ({ page }) => {
  await page.route('**/vendor/leaflet.js', route => route.abort());
  await page.route('**/vendor/chart.umd.min.js', route => route.abort());
  await ready(page);
  await expect(page.locator('#site-results .site-result').first()).toBeVisible();
  await expect(page.locator('#map-error')).toBeVisible();
  await expect(page.locator('#chart-fallback')).toBeVisible();
  await expect(page.locator('a[download]').first()).toBeVisible();
});

test('keyboard navigation, reduced motion and themes remain usable on mobile', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 320, height: 800 });
  await ready(page);
  await page.keyboard.press('Tab');
  await expect(page.locator('.skip-link')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.locator('.brand')).toBeFocused();
  await page.locator('#menu-toggle').click();
  await expect(page.locator('#menu-toggle')).toHaveAttribute('aria-expanded', 'true');
  await page.locator('#theme-toggle').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.locator('#site-search').fill('Menominee Acquisition Corporation');
  await expect(page.locator('#site-results .site-result').first()).toContainText('Menominee Acquisition Corporation');
  await page.locator('#site-results summary').first().click();
  const detail = page.locator('#site-results .site-detail').first();
  await expect(detail).toContainText('Record source set');
  const panel = await detail.boundingBox();
  expect(panel.width).toBeLessThanOrEqual(320);
  const geometry = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(geometry.width).toBeLessThanOrEqual(geometry.client + 1);
});

test('bundle selection scopes matching records and reset clears focus', async ({ page }) => {
  await ready(page);
  const card = page.locator('#bundle-grid .bcard').first();
  await card.click();
  await expect(page.locator('#focus-banner')).toBeVisible().catch(async () => expect(page.locator('.focus-banner')).toBeVisible());
  const count = await page.locator('#site-results .site-result').count();
  expect(count).toBeGreaterThan(0);
  expect(count).toBeLessThan(await recordCount(page));
  await page.locator('#f-reset').click();
  await expect(page.locator('#result-summary')).toContainText(`${await recordCount(page)} matching records`);
  await expect(page.locator('#bundle-clear')).toBeHidden();
});
