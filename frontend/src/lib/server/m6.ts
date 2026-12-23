import type { Cookies } from '@sveltejs/kit';
import { error } from '@sveltejs/kit';
import { ApiError, callApi } from './api';
import { unavailable } from './market';
import type { SiteConfig } from '$lib/m6/types';

interface Ctx { locals: App.Locals; cookies: Cookies }

const TTL_MS = 60_000;
let cached: { at: number; value: SiteConfig | null } | null = null;

/** Site settings for every page. Only this one public answer is kept on the server, for 60 seconds, and never holds user data. */
export async function siteConfig(requestId?: string): Promise<SiteConfig | null> {
	if (cached && Date.now() - cached.at < TTL_MS) return cached.value;
	let value: SiteConfig | null = null;
	try {
		value = await callApi<SiteConfig>('/v1/public/site-config', { requestId });
	} catch {
		value = null; // the guides still render; the contact cards hide and numbers read "a few"
	}
	cached = { at: Date.now(), value };
	return value;
}

/** Reads a public reference route without a token, so a cached answer can never hold signed-in data. */
export async function ref<T>(ctx: Ctx, path: string, query?: Record<string, string | undefined>): Promise<T> {
	const qs = new URLSearchParams();
	for (const [k, v] of Object.entries(query ?? {})) if (v) qs.set(k, v);
	try {
		return await callApi<T>(`/v1/public${path}${qs.size ? `?${qs}` : ''}`, { requestId: ctx.locals.requestId });
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) error(404, 'Not found');
		unavailable(e);
		throw e;
	}
}

/** Like ref, but a failure becomes null so one broken block does not take the page down. */
export async function refSoft<T>(ctx: Ctx, path: string, query?: Record<string, string | undefined>): Promise<T | null> {
	try {
		return await ref<T>(ctx, path, query);
	} catch {
		return null;
	}
}
