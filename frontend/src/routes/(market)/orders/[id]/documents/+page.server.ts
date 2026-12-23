import type { PageServerLoad } from './$types';
import { myRole, orderId, read } from '$lib/server/orders';
import type { DocsT, OrderDetail } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	const id = await orderId(ctx, '/documents');
	const [d, docs, role] = await Promise.all([read<OrderDetail>(ctx, `/v1/orders/${id}`), read<DocsT>(ctx, `/v1/orders/${id}/documents`), myRole(ctx)]);
	return { d, docs, role, slot: ctx.url.searchParams.get('slot') };
};
