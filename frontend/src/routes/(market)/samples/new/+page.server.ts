import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn } from '$lib/server/guard';
import { soft } from '$lib/server/market';
import type { ProductDetail } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const q = ctx.url.searchParams;
	const id = q.get('product') ?? '';
	const store = q.get('store') ?? '';
	const slug = q.get('slug') ?? '';
	if (!/^[0-9a-f-]{36}$/i.test(id) || !/^[a-z0-9-]{1,80}$/.test(store) || !/^[a-z0-9-]{1,120}$/.test(slug)) error(404, 'Choose a product first.');
	const product = await soft<ProductDetail>(ctx, `/v1/products/${store}/${slug}`);
	if (!product || product.id !== id) error(404, 'This product was not found.');
	return { product };
};
