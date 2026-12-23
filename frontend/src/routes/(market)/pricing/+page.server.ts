import type { PageServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { PlanT } from '$lib/m5/types';

export const load: PageServerLoad = (ctx) => {
	ctx.setHeaders({ 'cache-control': 'public, max-age=300' });
	// Streamed: the page header paints at once and the plans show a skeleton until they arrive.
	return { plans: soft<{ items: PlanT[] }>(ctx, '/v1/public/plans').then((res) => res?.items ?? null) };
};
