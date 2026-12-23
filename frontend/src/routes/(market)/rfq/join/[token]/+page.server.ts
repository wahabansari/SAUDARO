import type { PageServerLoad } from './$types';
import { ApiError } from '$lib/server/api';
import { pub } from '$lib/server/market';
import type { BoardDetail } from '$lib/rfq/types';

/** A private link: the token is checked by the server. Only people holding the link can open this page. */
export const load: PageServerLoad = async (ctx) => {
	const token = ctx.params.token;
	if (!/^[A-Za-z0-9_-]{16,100}$/.test(token)) return { invalid: true as const };
	try {
		const rfq = await pub<BoardDetail>(ctx, `/v1/rfqs/link/${token}`);
		return { invalid: false as const, rfq, token, signedIn: ctx.locals.signedIn };
	} catch (e) {
		if (e instanceof ApiError && e.status >= 500) throw e;
		if (e && typeof e === 'object' && 'status' in e && (e as { status: number }).status === 404) return { invalid: true as const };
		throw e;
	}
};
