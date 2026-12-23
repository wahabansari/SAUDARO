import type { PageServerLoad } from './$types';
import { refSoft } from '$lib/server/m6';
import type { IncotermRow } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const res = await refSoft<{ items: IncotermRow[] }>(ctx, '/incoterms');
	return { terms: res?.items ?? null };
};
