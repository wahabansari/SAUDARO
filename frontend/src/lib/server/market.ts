import type { Cookies } from '@sveltejs/kit';
import { error } from '@sveltejs/kit';
import { ApiError, callApi } from './api';
import { readTokens } from './session';

/** The API could not be reached or failed on its side: show the "try again later" page (503) instead of a crash (500). */
export function unavailable(e: unknown): void {
	if (e instanceof ApiError && e.status === 429) error(429, 'Too many requests');
	if (e instanceof ApiError && (e.status >= 500 || e.code === 'UNAVAILABLE')) error(503, 'Service unavailable');
}

interface Ctx { locals: App.Locals; cookies: Cookies }

/** Reads from the public API. Guests send no token, so a cached copy can never hold signed-in data. */
export async function pub<T>(ctx: Ctx, path: string, query?: Record<string, string | undefined>): Promise<T> {
	const qs = new URLSearchParams();
	for (const [k, v] of Object.entries(query ?? {})) if (v) qs.set(k, v);
	const token = ctx.locals.signedIn ? readTokens(ctx.cookies).access : null;
	try {
		return await callApi<T>(path + (qs.size ? `?${qs}` : ''), { token, requestId: ctx.locals.requestId });
	} catch (e) {
		if (e instanceof ApiError && e.status === 404) error(404, 'Not found');
		unavailable(e);
		throw e;
	}
}

/** Like pub, but a failure becomes null so one broken block does not take the page down. */
export async function soft<T>(ctx: Ctx, path: string, query?: Record<string, string | undefined>): Promise<T | null> {
	try {
		return await pub<T>(ctx, path, query);
	} catch {
		return null;
	}
}
