import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn } from '$lib/server/guard';
import { myRole, privatePage, read } from '$lib/server/orders';
import type { DisputeT } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	if (!/^[0-9a-f-]{36}$/i.test(ctx.params.id)) error(404, 'Not found');
	const [d, role] = await Promise.all([read<DisputeT>(ctx, `/v1/disputes/${ctx.params.id}`), myRole(ctx)]);
	return { d, role };
};
