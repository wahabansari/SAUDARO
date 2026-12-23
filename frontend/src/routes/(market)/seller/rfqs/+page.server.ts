import type { PageServerLoad } from './$types';
import { ApiError } from '$lib/server/api';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { ForMeItem } from '$lib/rfq/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const raw = ctx.url.searchParams.get('tab') ?? 'all';
	const tab = ['all', 'new', 'quoted'].includes(raw) ? raw : 'all';
	try {
		const list = await mine<{ items: ForMeItem[] }>(ctx, `/v1/rfqs/for-me?status=${tab}`);
		return { items: list.items, tab, noStore: false };
	} catch (e) {
		if (e instanceof ApiError && e.code === 'NO_STORE') return { items: [] as ForMeItem[], tab, noStore: true };
		throw e;
	}
};
