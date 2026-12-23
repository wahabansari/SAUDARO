import type { PageServerLoad } from './$types';
import { myRole, orderId, read } from '$lib/server/orders';
import type { OrderDetail, ReviewT } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	const id = await orderId(ctx, '/review');
	const [d, review, role] = await Promise.all([read<OrderDetail>(ctx, `/v1/orders/${id}`), read<ReviewT>(ctx, `/v1/orders/${id}/review`), myRole(ctx)]);
	return { d, review, role };
};
