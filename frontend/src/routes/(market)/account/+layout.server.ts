import type { LayoutServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { MeT } from '$lib/account/types';

export const load: LayoutServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	ctx.setHeaders({ 'cache-control': 'no-store' });
	return { me: await mine<MeT>(ctx, '/v1/me') };
};
