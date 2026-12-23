import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import { myRole, orderId, read } from '$lib/server/orders';
import type { OrderDetail, PaymentsT, PaySettings } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	const id = await orderId(ctx, '/payments');
	const [d, pay, role] = await Promise.all([read<OrderDetail>(ctx, `/v1/orders/${id}`), read<PaymentsT>(ctx, `/v1/orders/${id}/payments`), myRole(ctx)]);
	// Only the seller's owner or admin can read the saved template; others get no card.
	let template: PaySettings | null = null;
	if (d.order.my_side === 'seller' && (role === 'owner' || role === 'admin')) template = await mine<PaySettings>(ctx, '/v1/payment-settings').catch(() => null);
	return { d, pay, role, template, step: ctx.url.searchParams.get('step') };
};
