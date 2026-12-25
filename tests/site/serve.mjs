// Serves tracker/site on this machine for the two page tests, and lists its pages.
import { createServer } from 'node:http';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, extname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '../../tracker/site');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.woff2': 'font/woff2', '.png': 'image/png' };

export function pages() {
  const found = [];
  const walk = folder => readdirSync(folder, { withFileTypes: true }).forEach(e => e.isDirectory() ? walk(join(folder, e.name))
    : e.name === 'index.html' && found.push(relative(root, folder) ? relative(root, folder) + '/' : ''));
  walk(root);
  return found.sort();
}

export async function serve() {
  const server = createServer((request, answer) => {
    let path = join(root, decodeURIComponent(new URL(request.url, 'http://x').pathname));
    if (path.startsWith(root) && existsSync(path) && statSync(path).isDirectory()) path = join(path, 'index.html');
    if (!path.startsWith(root) || !existsSync(path)) { answer.writeHead(404); answer.end(); return; }
    answer.writeHead(200, { 'Content-Type': TYPES[extname(path)] || 'application/octet-stream' }); answer.end(readFileSync(path));
  });
  await new Promise(ready => server.listen(0, '127.0.0.1', ready));
  return { url: `http://127.0.0.1:${server.address().port}/`, close: () => { server.close(); server.closeAllConnections(); } };
}
