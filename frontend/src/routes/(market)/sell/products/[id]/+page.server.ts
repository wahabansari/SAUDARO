import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { mine } from '$lib/server/guard';
import { ApiError } from '$lib/server/api';
import type { ProductSelf } from '$lib/sell/types';

export const load: PageServerLoad = async (ctx) => {
	if (!/^[0-9a-f-]{36}$/.test(ctx.params.id)) error(404, 'Not found');
	try {
		return { product: await mine<ProductSelf>(ctx, `/v1/store/products/${ctx.params.id}`) };
	} catch (e) {
		if (e instanceof ApiError && e.status === 404) error(404, 'Product not found');
		throw e;
	}
};
