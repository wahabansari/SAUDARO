import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import { ApiError } from '$lib/server/api';
import { privatePage } from '$lib/server/orders';
import { readOr } from '$lib/server/m5';
import type { ShareData, ShareStats } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const raw = Number(ctx.url.searchParams.get('days'));
	const days = [7, 30, 90].includes(raw) ? raw : 30;
	try {
		const share = await mine<ShareData>(ctx, '/v1/stores/me/share');
		const stats = await readOr<ShareStats>(ctx, `/v1/stores/me/share/stats?days=${days}`, { days, total: 0, by_day: [], by_source: [] });
		return { state: 'ok' as const, share, stats, days };
	} catch (e) {
		if (e instanceof ApiError && (e.code === 'STORE_NOT_LIVE' || e.code === 'NO_STORE')) return { state: e.code === 'NO_STORE' ? ('none' as const) : ('draft' as const), share: null, stats: null, days };
		// A buying-only company has no store: say so instead of showing an error page.
		if (e instanceof ApiError && e.code === 'FORBIDDEN') return { state: 'buyer' as const, share: null, stats: null, days };
		throw e;
	}
};
