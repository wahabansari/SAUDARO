import type { PageServerLoad } from './$types';
import { pub, soft } from '$lib/server/market';
import type { ProductPage, ReviewPage, StoreDetail } from '$lib/market/types';

const TABS = ['products', 'about', 'certificates', 'reviews', 'faq'];

export const load: PageServerLoad = async (ctx) => {
	const slug = ctx.params.store;
	const u = ctx.url.searchParams;
	const tab = TABS.includes(u.get('tab') ?? '') ? u.get('tab')! : 'products';
	const typed = (u.get('q') ?? '').trim().slice(0, 80);
	const tags = (u.get('tags') ?? '').split(',').map((t) => t.trim().slice(0, 40)).filter(Boolean).slice(0, 6);
	const q = [typed, ...tags].join(' ').trim();
	const group = /^[a-z0-9-]{1,80}$/.test(u.get('group') ?? '') ? u.get('group')! : '';
	const sort = ['newest', 'price_asc', 'price_desc', 'moq_asc'].includes(u.get('sort') ?? '') ? u.get('sort')! : '';
	const query: Record<string, string | undefined> = { limit: '12', facets: '1', q: q.length >= 2 ? q : undefined, group: group || undefined, sort: sort || undefined };
	const store = await pub<StoreDetail>(ctx, `/v1/stores/${slug}`);
	const [products, reviews] = await Promise.all([
		soft<ProductPage>(ctx, `/v1/stores/${slug}/products`, query),
		soft<ReviewPage>(ctx, `/v1/stores/${slug}/reviews`, { limit: '10' })
	]);
	return { store, products, reviews, tab, filters: { q: typed.length >= 2 ? typed : '', tags, group, sort }, signedIn: ctx.locals.signedIn };
};
