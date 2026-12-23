import type { PageServerLoad } from './$types';
import { refSoft } from '$lib/server/m6';
import type { HelpHit, HelpTopic } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const q = (ctx.url.searchParams.get('q') ?? '').trim().slice(0, 80);
	const who = ctx.url.searchParams.get('for');
	const [topics, found] = await Promise.all([
		refSoft<{ items: HelpTopic[] }>(ctx, '/help/topics'),
		q.length >= 2 ? refSoft<{ items: HelpHit[] }>(ctx, '/help/search', { q }) : Promise.resolve(null)
	]);
	return { topics: topics?.items ?? null, q, found: found?.items ?? null, who: who === 'buyer' || who === 'seller' ? who : null };
};
