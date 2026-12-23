import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { CertT } from '$lib/sell/types';

export const load: PageServerLoad = async (ctx) => {
	const parent = await ctx.parent();
	return { certs: parent.isSeller ? await mine<CertT[]>(ctx, '/v1/store/certificates').catch(() => [] as CertT[]) : [] };
};
