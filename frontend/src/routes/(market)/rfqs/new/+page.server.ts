import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const me = await mine<{ role: string | null; company: { kind?: string } | null }>(ctx, '/v1/me');
	return { role: me.role ?? 'viewer', canBilling: ['owner', 'admin'].includes(me.role ?? ''), hasCompany: me.company !== null };
};
