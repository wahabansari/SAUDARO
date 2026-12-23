import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import { myRole, orderId, read } from '$lib/server/orders';
import type { DisputeRow, DisputeT, OrderDetail } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	const id = await orderId(ctx, '/dispute/new');
	const [d, role, list] = await Promise.all([
		read<OrderDetail>(ctx, `/v1/orders/${id}`),
		myRole(ctx),
		mine<{ items: DisputeRow[] }>(ctx, `/v1/disputes?order_id=${id}`).catch(() => ({ items: [] as DisputeRow[] }))
	]);
	const draft = list.items.find((x) => x.status === 'draft' && x.my_side === d.order.my_side);
	const live = list.items.find((x) => !['draft', 'resolved', 'withdrawn'].includes(x.status));
	return { d, role, draft: draft ? await mine<DisputeT>(ctx, `/v1/disputes/${draft.id}`) : null, existing: live ?? null };
};
