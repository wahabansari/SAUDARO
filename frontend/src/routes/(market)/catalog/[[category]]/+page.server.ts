import type { PageServerLoad } from './$types';
import { filtersFromUrl, filtersToApiParams } from '$lib/market/filters';
import { pub, soft } from '$lib/server/market';
import type { CategoryDetail, ProductPage } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => {
	const slug = ctx.params.category ?? null;
	const filters = filtersFromUrl(ctx.url);
	const query = filtersToApiParams(filters, { limit: '24', facets: '1', ...(slug ? { category: slug } : {}) });
	const [list, category] = await Promise.all([
		pub<ProductPage>(ctx, `/v1/products?${query}`),
		slug ? pub<CategoryDetail>(ctx, `/v1/categories/${slug}`) : Promise.resolve(null)
	]);
	return { list, category, slug, filters, signedIn: ctx.locals.signedIn };
};
