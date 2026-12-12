const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../../site');
const prefix = '/AI-energy-arbitrage-opportunities';
const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.csv': 'text/csv; charset=utf-8', '.geojson': 'application/geo+json; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png' };
async function installLocalSite(page) {
  await page.route('**/*', async route => {
    const requestUrl = new URL(route.request().url());
    if (requestUrl.origin !== 'http://127.0.0.1' || !requestUrl.pathname.startsWith(prefix)) return route.abort();
    let relative = requestUrl.pathname.slice(prefix.length);
    if (!relative || relative === '/') relative = '/index.html';
    const file = path.resolve(root, '.' + relative);
    if (!file.startsWith(root + path.sep) && file !== path.join(root, 'index.html')) return route.fulfill({ status: 403, body: 'Forbidden' });
    try {
      const body = fs.readFileSync(file);
      const ext = path.extname(file);
      const headers = ext === '.csv' || ext === '.geojson' ? { 'Content-Disposition': `attachment; filename="${path.basename(file)}"` } : {};
      return route.fulfill({ status: 200, contentType: types[ext] || 'application/octet-stream', headers, body });
    } catch { return route.fulfill({ status: 404, body: 'Not found' }); }
  });
}
module.exports = { installLocalSite };
