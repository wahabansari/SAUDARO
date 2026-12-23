import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn } from '$lib/server/guard';
import { privatePage, myRole, read } from '$lib/server/orders';
import type { PaySettings } from '$lib/orders/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const role = await myRole(ctx);
	if (role !== 'owner' && role !== 'admin') error(403, 'Only an owner or admin can change payment details.');
	return { settings: await read<PaySettings>(ctx, '/v1/payment-settings') };
};
