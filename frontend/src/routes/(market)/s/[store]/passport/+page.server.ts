import type { PageServerLoad } from './$types';
import { pub } from '$lib/server/market';
import type { Passport } from '$lib/market/types';

export const load: PageServerLoad = async (ctx) => ({
	passport: await pub<Passport>(ctx, `/v1/stores/${ctx.params.store}/passport`),
	signedIn: ctx.locals.signedIn
});
