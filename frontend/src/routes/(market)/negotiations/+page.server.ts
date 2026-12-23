import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { Negotiations } from '$lib/chat/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	return { n: await mine<Negotiations>(ctx, '/v1/negotiations') };
};
