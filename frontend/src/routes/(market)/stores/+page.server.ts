import type { PageServerLoad } from './$types';
import { pub } from '$lib/server/market';
import type { StorePage } from '$lib/market/types';

const SORTS = ['relevant', 'newest', 'years', 'rating'];

export const load: PageServerLoad = async (ctx) => {
	const u = ctx.url.searchParams;
	const q = (u.get('q') ?? '').trim().slice(0, 80);
	const category = /^[a-z0-9-]{1,80}$/.test(u.get('category') ?? '') ? u.get('category')! : '';
	const country = /^[A-Z]{2}$/.test(u.get('country') ?? '') ? u.get('country')! : '';
	const level = ['1', '2', '3'].includes(u.get('level') ?? '') ? u.get('level')! : '';
	const sort = SORTS.includes(u.get('sort') ?? '') ? u.get('sort')! : '';
	const query = new URLSearchParams({ limit: '24' });
	if (q.length >= 2) query.set('q', q);
	for (const [k, v] of Object.entries({ category, country, level, sort })) if (v) query.set(k, v);
	const list = await pub<StorePage>(ctx, `/v1/stores?${query}`);
	return { list, filters: { q: q.length >= 2 ? q : '', category, country, level, sort }, apiQuery: query.toString() };
};
