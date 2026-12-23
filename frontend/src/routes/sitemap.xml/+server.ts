import type { RequestHandler } from './$types';
import { callApi } from '$lib/server/api';

const STATIC = ['/', '/tools/hs-code-finder', '/tools/landed-cost', '/guides/incoterms', '/guides/shipping-customs', '/guides/customs-documents', '/guides/glossary',
	'/how-it-works', '/trade-assurance', '/safety-disputes', '/faqs', '/help', '/contact', '/catalog', '/stores', '/pricing'];
const MAX = 5000;
const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export const GET: RequestHandler = async ({ url }) => {
	let items: Array<{ path: string; changed: string }> = [];
	try {
		items = (await callApi<{ items: typeof items }>('/v1/public/content-index')).items;
	} catch {
		items = []; // the static pages are still listed
	}
	const seen = new Set<string>();
	const rows: string[] = [];
	for (const p of STATIC) { seen.add(p); rows.push(`<url><loc>${esc(url.origin + p)}</loc></url>`); }
	for (const it of items) {
		// Glossary terms are anchors on one page. Articles live under /help/articles.
		if (it.path.startsWith('/guides/glossary/')) continue;
		const path = it.path.startsWith('/help/') ? `/help/articles/${it.path.slice(6)}` : it.path;
		if (!/^\/[A-Za-z0-9/_-]+$/.test(path) || seen.has(path) || rows.length >= MAX) continue;
		seen.add(path);
		rows.push(`<url><loc>${esc(url.origin + path)}</loc>${/^\d{4}-\d{2}-\d{2}$/.test(it.changed) ? `<lastmod>${it.changed}</lastmod>` : ''}</url>`);
	}
	const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${rows.join('\n')}\n</urlset>\n`;
	return new Response(xml, { headers: { 'content-type': 'application/xml; charset=utf-8', 'cache-control': 'public, max-age=3600' } });
};
