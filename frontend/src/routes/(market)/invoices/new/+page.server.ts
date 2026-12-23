import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn, mine } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import { isId, readOr, readOr404 } from '$lib/server/m5';
import type { EligibleOrder, InvoiceFull, MyPlan } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const draftId = ctx.url.searchParams.get('draft');
	const orderId = ctx.url.searchParams.get('order');
	if ((draftId && !isId(draftId)) || (orderId && !isId(orderId))) error(404, 'Not found');
	const [orders, settings, plan, draft] = await Promise.all([
		readOr<{ items: EligibleOrder[] }>(ctx, '/v1/invoices/eligible-orders', { items: [] }),
		readOr<{ default_template: string; accent_color: string | null; default_terms: string | null; features: Record<string, unknown> } | null>(ctx, '/v1/invoice-settings', null),
		readOr<MyPlan | null>(ctx, '/v1/me/plan', null),
		draftId ? readOr404<InvoiceFull>(ctx, `/v1/invoices/${draftId}`) : Promise.resolve(null)
	]);
	if (draft && (draft.status !== 'draft' || draft.side !== 'issuer')) error(404, 'Not found');
	const me = await mine<{ company: { legal_name: string } | null }>(ctx, '/v1/me').catch(() => ({ company: null }));
	return { orders: orders.items, settings, plan, draft, orderId, issuer: me.company?.legal_name ?? 'Your company' };
};
