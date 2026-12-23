import type { Cookies } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';
import { ApiError, callApi, type SessionPayload } from './api';

const insecure = () => env.INSECURE_COOKIES === '1';
const names = () =>
	insecure()
		? { at: 'sd_at', rt: 'sd_rt', keep: 'sd_keep' }
		: { at: '__Host-sd_at', rt: '__Host-sd_rt', keep: '__Host-sd_keep' };

const WEEK = 60 * 60 * 24 * 7;

function options(maxAge: number | undefined) {
	return {
		path: '/',
		httpOnly: true,
		secure: !insecure(),
		sameSite: 'lax' as const,
		...(maxAge ? { maxAge } : {})
	};
}

export interface Tokens {
	access: string | null;
	refresh: string | null;
}

export function readTokens(cookies: Cookies): Tokens {
	const n = names();
	return { access: cookies.get(n.at) ?? null, refresh: cookies.get(n.rt) ?? null };
}

/** "Keep me signed in" off means session cookies that end with the browser. */
export function setSession(cookies: Cookies, tokens: SessionPayload, keep: boolean) {
	const n = names();
	cookies.set(n.at, tokens.access_token, options(keep ? tokens.expires_in : undefined));
	cookies.set(n.rt, tokens.refresh_token, options(keep ? WEEK : undefined));
	cookies.set(n.keep, keep ? '1' : '0', options(keep ? WEEK : undefined));
}

/** Whether this browser asked to stay signed in (the cookie lifetime a new session should copy). */
export function keepFlag(cookies: Cookies): boolean {
	return cookies.get(names().keep) !== '0';
}

// A sign-in that still needs its authenticator code holds the first-step token here, for 10 minutes, and no session.
export function setPending(cookies: Cookies, access: string, keep: boolean) {
	const name = insecure() ? 'sd_mfa' : '__Host-sd_mfa';
	cookies.set(name, JSON.stringify({ a: access, k: keep }), options(600));
}

export function readPending(cookies: Cookies): { access: string; keep: boolean } | null {
	try {
		const raw = cookies.get(insecure() ? 'sd_mfa' : '__Host-sd_mfa');
		const v = raw ? (JSON.parse(raw) as { a?: string; k?: boolean }) : null;
		return v && typeof v.a === 'string' ? { access: v.a, keep: v.k !== false } : null;
	} catch {
		return null;
	}
}

export function clearPending(cookies: Cookies) {
	cookies.delete(insecure() ? 'sd_mfa' : '__Host-sd_mfa', { path: '/' });
}

// A UX hint only (the API enforces the rule): this person's role needs two-step and it is not set up yet.
export function setGate(cookies: Cookies, on: boolean) {
	const name = insecure() ? 'sd_gate' : '__Host-sd_gate';
	if (on) cookies.set(name, '1', options(undefined));
	else cookies.delete(name, { path: '/' });
}

export function gateOn(cookies: Cookies): boolean {
	return cookies.get(insecure() ? 'sd_gate' : '__Host-sd_gate') === '1';
}

export function clearSession(cookies: Cookies) {
	const n = names();
	for (const name of [n.at, n.rt, n.keep]) cookies.delete(name, { path: '/' });
	setGate(cookies, false);
	clearPending(cookies);
}

/** Only the expiry is read, to decide when to refresh. Claims are never trusted for access decisions. */
export function secondsLeft(access: string | null): number {
	if (!access) return 0;
	try {
		const part = access.split('.')[1];
		const json = JSON.parse(Buffer.from(part, 'base64url').toString('utf8')) as { exp?: number };
		return typeof json.exp === 'number' ? json.exp - Math.floor(Date.now() / 1000) : 0;
	} catch {
		return 0;
	}
}

// Refresh tokens are single use, so parallel requests of one session share one refresh.
const inFlight = new Map<string, Promise<SessionPayload | null>>();

export async function refreshSession(
	cookies: Cookies,
	refresh: string,
	ip: string | null,
	requestId: string
): Promise<string | null> {
	let job = inFlight.get(refresh);
	if (!job) {
		job = callApi<SessionPayload>('/v1/auth/refresh', {
			body: { refresh_token: refresh },
			ip,
			requestId
		})
			.catch((e: unknown) => {
				if (e instanceof ApiError && e.status >= 500) throw e;
				return null;
			})
			.finally(() => setTimeout(() => inFlight.delete(refresh), 10_000));
		inFlight.set(refresh, job);
	}
	const fresh = await job;
	if (!fresh) {
		clearSession(cookies);
		return null;
	}
	const keep = cookies.get(names().keep) !== '0';
	setSession(cookies, fresh, keep);
	return fresh.access_token;
}
