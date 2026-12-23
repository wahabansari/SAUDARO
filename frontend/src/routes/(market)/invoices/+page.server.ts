import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import { readOr } from '$lib/server/m5';
import type { InvoicePage, Summary } from '$lib/m5/types';

const STATUSES = ['draft', 'sent', 'viewed', 'accepted', 'paid', 'overdue', 'expired', 'void'];

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const p = ctx.url.searchParams;
	const wantReceived = p.get('view') === 'received';
	const status = STATUSES.includes(p.get('status') ?? '') ? p.get('status')! : '';
	const q = (p.get('q') ?? '').trim().slice(0, 60);
	const cursor = p.get('cursor');
	const path = wantReceived ? '/v1/invoices/received' : '/v1/invoices';
	const query = ['limit=20', status ? `status=${status}` : '', q ? `q=${encodeURIComponent(q)}` : '', cursor ? `cursor=${encodeURIComponent(cursor)}` : ''].filter(Boolean).join('&');
	const empty: InvoicePage = { items: [], next_cursor: null };
	const [page, summary, other] = await Promise.all([
		mine<InvoicePage>(ctx, `${path}?${query}`),
		readOr<Summary>(ctx, '/v1/invoices/summary', { currencies: [], counts: {} }),
		// Is there anything on the other side? It decides whether the switch is shown.
		readOr<InvoicePage>(ctx, `${wantReceived ? '/v1/invoices' : '/v1/invoices/received'}?limit=1`, empty)
	]);
	return { page, summary, view: wantReceived ? 'received' : 'issued', status, q, hasOther: other.items.length > 0 };
};
