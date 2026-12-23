import { error } from '@sveltejs/kit';
import { ApiError } from './api';
import { mine } from './guard';
import type { Cookies } from '@sveltejs/kit';

interface Ctx { locals: App.Locals; cookies: Cookies; url: URL }
const UUID = /^[0-9a-f-]{36}$/i;

export const isId = (v: string): boolean => UUID.test(v);
/** Reads a private path and turns a missing record into the standard not found page. */
export async function readOr404<T>(ctx: Ctx, path: string): Promise<T> {
	try {
		return await mine<T>(ctx, path);
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) error(404, 'Not found');
		throw e;
	}
}
/** Reads a private path and returns the fallback when the caller may not see it (for optional extras). */
export async function readOr<T>(ctx: Ctx, path: string, fallback: T): Promise<T> {
	try {
		return await mine<T>(ctx, path);
	} catch (e) {
		if (e instanceof ApiError && [401, 403, 404, 409].includes(e.status)) return fallback;
		throw e;
	}
}
