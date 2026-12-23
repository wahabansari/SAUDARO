import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import type { DisputeRow } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const tab = ctx.url.searchParams.get('tab') === 'resolved' ? 'resolved' : 'open';
	const order = ctx.url.searchParams.get('order');
	const q = new URLSearchParams({ limit: '50' });
	if (order && /^[0-9a-f-]{36}$/i.test(order)) q.set('order_id', order);
	const all = await mine<{ items: DisputeRow[] }>(ctx, `/v1/disputes?${q}`);
	const done = (s: string) => s === 'resolved' || s === 'withdrawn';
	return { tab, items: all.items.filter((d) => (tab === 'resolved') === done(d.status)), counts: { open: all.items.filter((d) => !done(d.status)).length, resolved: all.items.filter((d) => done(d.status)).length } };
};
