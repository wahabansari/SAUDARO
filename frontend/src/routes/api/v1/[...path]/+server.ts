import { error, type RequestHandler } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';
import { readTokens, refreshSession, secondsLeft } from '$lib/server/session';

/** Only these backend paths are reachable from the browser. */
const ALLOW: Array<{ methods: string[]; pattern: RegExp; open?: boolean }> = [
	{ methods: ['GET', 'PATCH'], pattern: /^me$/ },
	{ methods: ['GET', 'PUT'], pattern: /^me\/notification-preferences$/ },
	{ methods: ['GET', 'PUT'], pattern: /^company$/ },
	{ methods: ['POST'], pattern: /^company\/reveal-numbers$/ },
	{ methods: ['GET'], pattern: /^company\/members$/ },
	{ methods: ['PATCH', 'DELETE'], pattern: /^company\/members\/[0-9a-f-]{36}$/ },
	{ methods: ['GET', 'POST'], pattern: /^company\/invitations$/ },
	{ methods: ['DELETE'], pattern: /^company\/invitations\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^fx-rates$/, open: true },
	{ methods: ['POST'], pattern: /^auth\/(change-password|logout)$/ },
	// Module 2. "open" routes answer guests too: they are sent without a token when nobody is signed in.
	{ methods: ['GET'], pattern: /^(products|stores|categories|home|verification\/levels)$/, open: true },
	{ methods: ['GET'], pattern: /^(products|stores)\/[a-z0-9-]+(\/[a-z0-9-]+)?(\/(products|reviews|passport|tiers))?$/, open: true },
	{ methods: ['POST'], pattern: /^products\/[a-z0-9-]+\/[a-z0-9-]+\/view$/, open: true },
	{ methods: ['POST'], pattern: /^products\/[a-z0-9-]+\/[a-z0-9-]+\/documents\/[0-9a-f-]{36}\/link$/ },
	{ methods: ['GET'], pattern: /^me\/saved\/(stores|products)$/ },
	{ methods: ['PUT', 'DELETE'], pattern: /^me\/saved\/(stores\/[a-z0-9-]+|products\/[0-9a-f-]{36})$/ },
	{ methods: ['GET', 'PUT', 'DELETE'], pattern: /^me\/compare$/ },
	{ methods: ['POST'], pattern: /^reports$/ }
];
const MAX_BODY = 1_000_000;
const TIMEOUT_MS = 15_000;

function fail(status: number, code: string, message: string, requestId: string) {
	return new Response(JSON.stringify({ error: { code, message, request_id: requestId } }), {
		status,
		headers: { 'content-type': 'application/json', 'cache-control': 'no-store' }
	});
}

const handler: RequestHandler = async (event) => {
	const { request, params, cookies, locals } = event;
	const method = request.method;
	const path = params.path ?? '';
	const rule = ALLOW.find((r) => r.pattern.test(path));
	if (!rule || !rule.methods.includes(method)) error(404, 'Not found');

	if (method !== 'GET') {
		if (request.headers.get('origin') !== event.url.origin) {
			return fail(403, 'FORBIDDEN', 'This request is not allowed.', locals.requestId);
		}
		if (!(request.headers.get('content-type') ?? '').startsWith('application/json')) {
			return fail(403, 'FORBIDDEN', 'This request is not allowed.', locals.requestId);
		}
	}
	const body = method === 'GET' ? undefined : await request.text();
	if (body && new TextEncoder().encode(body).length > MAX_BODY) {
		return fail(413, 'PAYLOAD_TOO_LARGE', 'That request is too large.', locals.requestId);
	}

	let { access, refresh } = readTokens(cookies);
	let ip: string | null = null;
	try {
		ip = event.getClientAddress();
	} catch {
		ip = null;
	}
	if ((!access || secondsLeft(access) <= 60) && refresh) {
		access = await refreshSession(cookies, refresh, ip, locals.requestId);
	}
	if (!access && !rule.open) return fail(401, 'AUTH_SESSION_ENDED', 'Please sign in again.', locals.requestId);

	const target = (env.API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '') + '/v1/' + path + event.url.search;
	const send = (token: string | null) =>
		fetch(target, {
			method,
			body,
			redirect: 'error',
			signal: AbortSignal.timeout(TIMEOUT_MS),
			headers: {
				accept: 'application/json',
				...(body ? { 'content-type': 'application/json' } : {}),
				...(token ? { authorization: `Bearer ${token}` } : {}),
				'x-request-id': locals.requestId,
				...(ip ? { 'x-forwarded-for': ip } : {})
			}
		});

	let upstream: Response;
	try {
		upstream = await send(access);
		if (upstream.status === 401 && refresh && access) {
			const next = await refreshSession(cookies, refresh, ip, locals.requestId);
			if (next) upstream = await send(next);
		}
	} catch {
		return fail(503, 'UNAVAILABLE', 'We could not reach the server. Please try again.', locals.requestId);
	}
	if (upstream.status === 401 && !rule.open) {
		return fail(401, 'AUTH_SESSION_ENDED', 'Please sign in again.', locals.requestId);
	}
	const headers = new Headers({ 'cache-control': 'no-store' });
	const type = upstream.headers.get('content-type');
	if (type) headers.set('content-type', type);
	return new Response(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers });
};

export const GET = handler;
export const POST = handler;
export const PUT = handler;
export const PATCH = handler;
export const DELETE = handler;
