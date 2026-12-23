import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { VerificationT } from '$lib/sell/types';

export const load: PageServerLoad = async (ctx) => {
	const parent = await ctx.parent();
	return { v: parent.isSeller ? await mine<VerificationT>(ctx, '/v1/store/verification').catch(() => null) : null };
};
