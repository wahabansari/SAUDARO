import type { PageServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { PlanT } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	ctx.setHeaders({ 'cache-control': 'public, max-age=300' });
	const res = await soft<{ items: PlanT[] }>(ctx, '/v1/public/plans');
	return { plans: res?.items ?? null };
};
