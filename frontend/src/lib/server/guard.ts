import { redirect } from '@sveltejs/kit';
import type { Cookies } from '@sveltejs/kit';
import { callApi } from './api';
import { readTokens } from './session';

interface Ctx { locals: App.Locals; cookies: Cookies; url: URL }

/** Private pages never render for a guest: they go to sign in and come back afterwards. */
export function requireSignedIn(ctx: Pick<Ctx, 'locals' | 'url'>): void {
	if (!ctx.locals.signedIn) redirect(303, `/login?next=${encodeURIComponent(ctx.url.pathname + ctx.url.search)}`);
}

/** Reads a private API path as the signed-in user. */
export function mine<T>(ctx: Ctx, path: string): Promise<T> {
	return callApi<T>(path, { token: readTokens(ctx.cookies).access, requestId: ctx.locals.requestId });
}
