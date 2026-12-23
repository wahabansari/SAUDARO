import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { RfqPage } from '$lib/rfq/types';

const TABS = ['all', 'open', 'quotes_received', 'draft', 'closed'] as const;

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const raw = ctx.url.searchParams.get('tab') ?? 'all';
	const tab = (TABS as readonly string[]).includes(raw) ? raw : 'all';
	const q = (ctx.url.searchParams.get('q') ?? '').slice(0, 60);
	const qs = new URLSearchParams({ status: tab });
	if (q.trim().length >= 2) qs.set('q', q.trim());
	const list = await mine<RfqPage>(ctx, `/v1/rfqs?${qs}`);
	return { list, tab, q };
};
