import type { PageServerLoad } from './$types';
import { pub, soft } from '$lib/server/market';
import type { CategoryDetail, ProductPage } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => {
	const slug = ctx.params.slug;
	const category = await pub<CategoryDetail>(ctx, `/v1/categories/${slug}`);
	const popular = await soft<ProductPage>(ctx, '/v1/products', { category: slug, limit: '6', sort: 'relevant' });
	return { category, popular: popular?.items ?? [], signedIn: ctx.locals.signedIn };
};
