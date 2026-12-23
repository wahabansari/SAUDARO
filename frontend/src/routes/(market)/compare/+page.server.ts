import type { PageServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { StoreDetail } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => {
	const slugs = [...new Set((ctx.url.searchParams.get('stores') ?? '').split(',').map((s) => s.trim()).filter((s) => /^[a-z0-9-]{1,80}$/.test(s)))].slice(0, 4);
	const stores = (await Promise.all(slugs.map((s) => soft<StoreDetail>(ctx, `/v1/stores/${s}`)))).filter((s): s is StoreDetail => s !== null);
	return { stores, requested: slugs.length, signedIn: ctx.locals.signedIn };
};
