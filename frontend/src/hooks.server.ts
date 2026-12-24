import type { Handle, HandleServerError } from '@sveltejs/kit';
import { readTokens, refreshSession, secondsLeft, clearSession } from '$lib/server/session';

const HEADERS: Record<string, string> = {
	'x-content-type-options': 'nosniff',
	'x-frame-options': 'DENY',
	'permissions-policy': 'camera=(), microphone=(), geolocation=()',
	'cross-origin-opener-policy': 'same-origin',
	'strict-transport-security': 'max-age=31536000; includeSubDomains',
	'referrer-policy': 'no-referrer'
};

export const handle: Handle = async ({ event, resolve }) => {
	const requestId = event.request.headers.get('x-request-id')?.slice(0, 64) || crypto.randomUUID();
	event.locals.requestId = requestId;
	event.locals.signedIn = false;

	const { access, refresh } = readTokens(event.cookies);
	let ip: string | null = null;
	try {
		ip = event.getClientAddress();
	} catch {
		ip = null;
	}
	if (access && secondsLeft(access) > 60) {
		event.locals.signedIn = true;
	} else if (refresh) {
		try {
			event.locals.signedIn = (await refreshSession(event.cookies, refresh, ip, requestId)) !== null;
		} catch {
			// The API is down: keep the cookies, show the page as signed out for this request.
			event.locals.signedIn = false;
		}
	} else if (access) {
		clearSession(event.cookies);
	}

	const response = await resolve(event);
	for (const [k, v] of Object.entries(HEADERS)) response.headers.set(k, v);
	if ((response.headers.get('content-type') ?? '').includes('text/html')) {
		response.headers.set('cache-control', 'no-store');
	}
	response.headers.set('x-request-id', requestId);
	return response;
};

export const handleError: HandleServerError = ({ error, event, status }) => {
	if (status === 404) return { message: 'Page not found', requestId: event.locals.requestId };
	const requestId = event.locals.requestId;
	console.error(JSON.stringify({ event: 'unhandled', requestId, path: event.url.pathname, error: String(error) }));
	return { message: 'Something went wrong on our side.', requestId };
};
