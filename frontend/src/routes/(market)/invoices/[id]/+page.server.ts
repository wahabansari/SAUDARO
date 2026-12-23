import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import { isId, readOr, readOr404 } from '$lib/server/m5';
import { mine } from '$lib/server/guard';
import type { InvoiceEvent, InvoiceFull } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	if (!isId(ctx.params.id)) error(404, 'Not found');
	const [inv, events, me] = await Promise.all([
		readOr404<InvoiceFull>(ctx, `/v1/invoices/${ctx.params.id}`),
		readOr<{ items: InvoiceEvent[] }>(ctx, `/v1/invoices/${ctx.params.id}/events`, { items: [] }),
		mine<{ role: string | null; company: { legal_name: string } | null }>(ctx, '/v1/me').catch(() => ({ role: null, company: null }))
	]);
	// A draft belongs in the builder.
	return { inv, events: events.items, role: me.role, me: me.company?.legal_name ?? '' };
};
