import type { PageServerLoad } from './$types';
import { pub, soft } from '$lib/server/market';
import type { ProductDetail, ReviewPage, StoreDetail } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => {
	const { store, product } = ctx.params;
	const detail = await pub<ProductDetail>(ctx, `/v1/products/${store}/${product}`);
	const [storeDetail, reviews] = await Promise.all([
		soft<StoreDetail>(ctx, `/v1/stores/${store}`),
		soft<ReviewPage>(ctx, `/v1/stores/${store}/reviews`, { limit: '5' })
	]);
	return { detail, storeDetail, reviews, store, signedIn: ctx.locals.signedIn };
};
