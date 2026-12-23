import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import { readOr } from '$lib/server/m5';
import type { MyPlan, PlanT } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	const [mePlan, plans] = await Promise.all([
		mine<MyPlan>(ctx, '/v1/me/plan'),
		readOr<{ items: PlanT[] }>(ctx, '/v1/public/plans', { items: [] })
	]);
	return { mePlan, plans: plans.items };
};
