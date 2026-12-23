import { redirect } from '@sveltejs/kit';
import type { Cookies } from '@sveltejs/kit';
import { ApiError, callApi } from './api';
import { clearSession, readTokens } from './session';
import { unavailable } from './market';

interface Ctx { locals: App.Locals; cookies: Cookies; url: URL }

/** Private pages never render for a guest: they go to sign in and come back afterwards. */
export function requireSignedIn(ctx: Pick<Ctx, 'locals' | 'url'>): void {
	if (!ctx.locals.signedIn) redirect(303, `/login?next=${encodeURIComponent(ctx.url.pathname + ctx.url.search)}`);
}

/** Reads a private API path as the signed-in user. */
export async function mine<T>(ctx: Ctx, path: string): Promise<T> {
	try {
		return await callApi<T>(path, { token: readTokens(ctx.cookies).access, requestId: ctx.locals.requestId });
	} catch (e) {
		// The API no longer accepts this session (revoked, member removed): sign in again instead of an error page.
		if (e instanceof ApiError && e.status === 401) {
			clearSession(ctx.cookies);
			redirect(303, `/login?next=${encodeURIComponent(ctx.url.pathname + ctx.url.search)}`);
		}
		unavailable(e);
		throw e;
	}
}
