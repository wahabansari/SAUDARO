import type { PageServerLoad } from './$types';
import { refSoft } from '$lib/server/m6';
import type { Faq } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const res = await refSoft<{ items: Faq[] }>(ctx, '/faqs');
	return { faqs: res?.items ?? null };
};
