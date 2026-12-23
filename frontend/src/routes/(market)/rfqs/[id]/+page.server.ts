import type { PageServerLoad } from './$types';
import { error, redirect } from '@sveltejs/kit';
import { ApiError } from '$lib/server/api';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { Question, Quote, Rfq } from '$lib/rfq/types';

const SORTS = ['price', 'lead_time', 'rating', 'newest'];

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const id = ctx.params.id;
	if (!/^[0-9a-f-]{36}$/.test(id)) error(404, 'Not found');
	const sortRaw = ctx.url.searchParams.get('sort') ?? 'price';
	const sort = SORTS.includes(sortRaw) ? sortRaw : 'price';
	const verified = ctx.url.searchParams.get('verified') === '1';
	try {
		const rfq = await mine<Rfq>(ctx, `/v1/rfqs/${id}`);
		if (rfq.status === 'draft') redirect(303, `/rfqs/${id}/edit`);
		const qs = new URLSearchParams({ sort });
		if (verified) qs.set('verified', 'true');
		const [quotes, questions, me] = await Promise.all([
			mine<{ items: Quote[] }>(ctx, `/v1/rfqs/${id}/quotes?${qs}`),
			mine<{ items: Question[] }>(ctx, `/v1/rfqs/${id}/questions`),
			mine<{ role: string | null }>(ctx, '/v1/me')
		]);
		return {
			rfq,
			quotes: quotes.items,
			questions: questions.items,
			role: me.role ?? 'viewer',
			sort,
			verified,
			serverNow: Date.now()
		};
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) error(404, 'Not found');
		throw e;
	}
};
