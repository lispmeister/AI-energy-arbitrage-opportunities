const { defineConfig } = require('@playwright/test');
module.exports = defineConfig({
  testDir: './tests/browser', timeout: 45_000, expect: { timeout: 8_000 }, fullyParallel: false,
  reporter: 'list', use: { baseURL: 'http://127.0.0.1/AI-energy-arbitrage-opportunities/', browserName: 'chromium', trace: 'retain-on-failure', screenshot: 'only-on-failure' }
});
