import type { PageServerLoad } from './$types';
import { pub } from '$lib/server/market';
import type { BoardPage } from '$lib/rfq/types';

const SLUG = /^[a-z0-9-]{1,80}$/;
const pick = (v: string | null, re: RegExp) => (v && re.test(v) ? v : '');

export const load: PageServerLoad = async (ctx) => {
	const q = ctx.url.searchParams;
	const filters = {
		category: pick(q.get('category'), SLUG),
		country: pick(q.get('country'), /^[A-Z]{2}$/),
		incoterm: pick(q.get('incoterm'), /^[A-Z]{3}$/)
	};
	const list = await pub<BoardPage>(ctx, '/v1/board', filters);
	return { filters, list, signedIn: ctx.locals.signedIn };
};
