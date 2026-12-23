import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { ProductRow } from '$lib/sell/types';

export const load: PageServerLoad = async (ctx) => {
	const parent = await ctx.parent();
	if (!parent.isSeller || !parent.store?.exists) return { items: [] as ProductRow[] };
	const r = await mine<{ items: ProductRow[] }>(ctx, '/v1/store/products?limit=100').catch(() => ({ items: [] as ProductRow[] }));
	return { items: r.items };
};
