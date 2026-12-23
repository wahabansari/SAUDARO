import type { PageServerLoad } from './$types';
import { myRole, orderId, read } from '$lib/server/orders';
import type { OrderDetail, RefundT } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	const id = await orderId(ctx);
	const [d, role, refunds] = await Promise.all([
		read<OrderDetail>(ctx, `/v1/orders/${id}`),
		myRole(ctx),
		read<{ items: RefundT[] }>(ctx, `/v1/orders/${id}/refunds`)
	]);
	return { d, role, refunds: refunds.items };
};
