import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { SecurityEventT, SecurityOverviewT, SecuritySessionT } from '$lib/account/types';

export const load: PageServerLoad = async (ctx) => {
	const [overview, events, sessions] = await Promise.all([
		mine<SecurityOverviewT>(ctx, '/v1/security/overview'),
		mine<{ items: SecurityEventT[] }>(ctx, '/v1/security/events').catch(() => ({ items: [] as SecurityEventT[] })),
		mine<{ items: SecuritySessionT[] }>(ctx, '/v1/security/sessions').catch(() => ({ items: [] as SecuritySessionT[] }))
	]);
	return { overview, events: events.items, sessions: sessions.items, setup: ctx.url.searchParams.get('setup') === '1', recovered: ctx.url.searchParams.get('recovered') === '1', secure: ctx.url.searchParams.get('secure') === '1' };
};
