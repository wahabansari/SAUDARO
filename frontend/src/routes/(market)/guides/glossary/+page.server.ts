import type { PageServerLoad } from './$types';
import { refSoft } from '$lib/server/m6';
import type { GlossaryTerm } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const res = await refSoft<{ letters: Array<{ letter: string; terms: GlossaryTerm[] }> }>(ctx, '/glossary');
	return { letters: res?.letters ?? null };
};
