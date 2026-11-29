/* Read-only browser regression check against an authenticated local app.
   BNB_BASE_URL defaults to the local dev server with automatic admin login.
   Requires Playwright and an installed Chromium browser; set BNB_BROWSER_PATH
   when using a system browser. No forms are saved and no records are changed. */
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

async function main() {
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.BNB_BROWSER_PATH ? { executablePath: process.env.BNB_BROWSER_PATH } : {}),
  });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const base = process.env.BNB_BASE_URL || 'http://localhost:8000';
    const routes = ['/links', '/posts', '/channels', '/channels/parse', '/digest', '/account', '/collections', '/quality'];
    for (const width of [1920, 1440, 1024, 768, 520, 390, 320]) {
      await page.setViewportSize({ width, height: 1000 });
      for (const route of routes) {
        const response = await page.goto(base + route);
        assert(response.ok(), `${route}: HTTP ${response.status()}`);
        assert(new URL(page.url()).pathname === route, `Authentication required for ${route}`);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${route}: page overflow at ${width}`);
      }
      await page.goto(base + '/links');
      const rows = page.locator('.data-table-links tbody tr');
      assert(await rows.count(), 'Use a database with at least one link to check column layout');
      // Stress layout in the DOM only, including future long taxonomy values.
      await rows.first().evaluate(row => {
        row.querySelector('.col-area').innerHTML = '<span class="tag">Product &amp; Business</span>';
        row.querySelector('.col-desc').textContent = 'https://example.com/' + 'long-url-without-spaces'.repeat(30);
        row.querySelector('.col-tags').innerHTML = '<div class="tags"><span class="tag">interoperability-and-long-taxonomy</span></div>';
      });
      const spills = await page.locator('.data-table-links tbody td').evaluateAll(cells => cells.flatMap(cell =>
        [...cell.children].filter(child => child.getBoundingClientRect().right > cell.getBoundingClientRect().right - 10)
          .map(child => `${cell.className} > ${child.tagName}`)));
      assert.deepEqual(spills, [], `Links: overlapping columns at ${width}`);
      for (const name of ['Tags', 'Add link', 'Download current results']) {
        const details = page.locator('details').filter({ has: page.locator('summary', { hasText: name }) }).last();
        await details.locator('summary').click();
        const box = await details.locator('.tag-select-menu').boundingBox();
        assert(box.x >= 0 && box.x + box.width <= width + 1, `${name}: menu outside viewport at ${width}`);
        await details.locator('summary').click();
      }
      await page.locator('[data-saved-views] summary').click();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `Saved views: overflow at ${width}`);
      await rows.first().getByRole('button', { name: 'Edit', exact: true }).click();
      const editor = page.locator('[data-autosave]');
      await editor.waitFor();
      assert(await editor.evaluate(form => form.getBoundingClientRect().width <= innerWidth), `Editor too wide at ${width}`);
      await editor.getByRole('button', { name: 'Close', exact: true }).click();
      await page.locator('tbody .priority-select').first().waitFor();
      await page.goto(base + '/account');
      for (const tab of ['profile', 'team', 'stats', 'sub']) {
        await page.locator(`label[for="tab-${tab}"]`).click();
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `Account/${tab}: overflow at ${width}`);
      }
      console.log(`PASS ${width}px: eight pages, columns, menus, saved views, HTMX editor, account tabs`);
    }
    assert.deepEqual(errors, [], 'Browser JavaScript errors');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
