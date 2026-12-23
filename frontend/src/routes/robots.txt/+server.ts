import type { RequestHandler } from './$types';

export const GET: RequestHandler = ({ url }) => {
	const body = ['User-agent: *', 'Allow: /', 'Disallow: /api/', 'Disallow: /account', 'Disallow: /orders', 'Disallow: /invoices', 'Disallow: /rfqs', 'Disallow: /seller', 'Disallow: /sell', 'Disallow: /chats', 'Disallow: /notifications', 'Disallow: /disputes', 'Disallow: /negotiations', '', `Sitemap: ${url.origin}/sitemap.xml`, ''].join('\n');
	return new Response(body, { headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'public, max-age=3600' } });
};
