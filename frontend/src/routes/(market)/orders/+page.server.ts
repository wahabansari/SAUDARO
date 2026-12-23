import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import type { OrderPage } from '$lib/orders/types';

const TABS: Record<string, string> = { all: '', action: 'needs_action=true', active: 'status=active', shipped: 'status=shipped', completed: 'status=completed', cancelled: 'status=cancelled' };

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const tab = ctx.url.searchParams.get('tab') ?? 'all';
	const role = ctx.url.searchParams.get('role');
	const cursor = ctx.url.searchParams.get('cursor');
	const q = ['limit=20', TABS[tab] ?? '', role === 'buyer' || role === 'seller' ? `role=${role}` : '', cursor ? `cursor=${encodeURIComponent(cursor)}` : '']
		.filter(Boolean)
		.join('&');
	return { page: await mine<OrderPage>(ctx, `/v1/orders?${q}`), tab: tab in TABS ? tab : 'all', role: role === 'buyer' || role === 'seller' ? role : '' };
};
