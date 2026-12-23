import type { LayoutServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { StoreSelf } from '$lib/sell/types';
import type { MeT } from '$lib/account/types';

export const load: LayoutServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	ctx.setHeaders({ 'cache-control': 'no-store' });
	const me = await mine<MeT>(ctx, '/v1/me');
	const isSeller = Boolean(me.company) && me.company!.kind !== 'importer';
	const store = isSeller ? await mine<StoreSelf>(ctx, '/v1/store') : null;
	return { me, isSeller, store, role: me.role };
};
