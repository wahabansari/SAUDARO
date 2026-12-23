import { isRedirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { ref, refSoft } from '$lib/server/m6';
import { mine } from '$lib/server/guard';
import { parseHs } from '$lib/m6/text';
import type { CalcOptions, EstimateRow, HsDetail } from '$lib/m6/types';

export const load: PageServerLoad = async (ctx) => {
	const code = parseHs(ctx.url.searchParams.get('hs'));
	const [options, hs] = await Promise.all([
		ref<CalcOptions>(ctx, '/tools/landed-cost/options').catch(() => null),
		code ? refSoft<HsDetail>(ctx, `/hs/${code}`) : Promise.resolve(null)
	]);
	let estimates: EstimateRow[] = [];
	let role: string | null = null;
	if (ctx.locals.signedIn) {
		try {
			const me = await mine<{ role: string | null }>(ctx, '/v1/me');
			role = me.role;
			if (role) estimates = (await mine<{ items: EstimateRow[] }>(ctx, '/v1/me/landed-cost-estimates?limit=50')).items;
		} catch (e) {
			if (isRedirect(e)) throw e;
			estimates = [];
		}
	}
	return { options, hs, hsAsked: code, estimates, role, hasQuery: ctx.url.searchParams.has('hs') };
};
