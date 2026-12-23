import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { pub, soft } from '$lib/server/market';
import type { BoardDetail, Question } from '$lib/rfq/types';

export const load: PageServerLoad = async (ctx) => {
	const number = ctx.params.number;
	if (!/^RFQ-\d{4}-\d{5}$/.test(number)) error(404, 'Not found');
	const rfq = await pub<BoardDetail>(ctx, `/v1/board/${number}`);
	const signedIn = ctx.locals.signedIn;
	const [store, questions] = await Promise.all([
		signedIn ? soft<{ status: string }>(ctx, '/v1/store') : Promise.resolve(null),
		signedIn && rfq.full && rfq.id ? soft<Question[]>(ctx, `/v1/rfqs/${rfq.id}/my-questions`) : Promise.resolve(null)
	]);
	return { rfq, signedIn, hasStore: store?.status === 'published', questions: questions ?? [] };
};
