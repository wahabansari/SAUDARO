import { env } from '$env/dynamic/private';
import type { RequestHandler } from '@sveltejs/kit';
import { readTokens, refreshSession, secondsLeft } from '$lib/server/session';

/**
 * Passes the live event stream through. EventSource cannot send an Authorization header, so the browser opens this
 * same-origin route and the server adds the bearer token from the session cookies.
 */
export const GET: RequestHandler = async (event) => {
	const { request, cookies, locals } = event;
	let { access, refresh } = readTokens(cookies);
	let ip: string | null = null;
	try {
		ip = event.getClientAddress();
	} catch {
		ip = null;
	}
	if ((!access || secondsLeft(access) <= 60) && refresh) access = await refreshSession(cookies, refresh, ip, locals.requestId);
	if (!access) return new Response(null, { status: 401, headers: { 'cache-control': 'no-store' } });
	const last = request.headers.get('last-event-id');
	let upstream: Response;
	try {
		upstream = await fetch((env.API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '') + '/v1/stream', {
			signal: request.signal,
			redirect: 'error',
			headers: {
				accept: 'text/event-stream',
				authorization: `Bearer ${access}`,
				'x-request-id': locals.requestId,
				...(last && /^\d{1,18}$/.test(last) ? { 'last-event-id': last } : {}),
				...(ip ? { 'x-forwarded-for': ip } : {})
			}
		});
	} catch {
		return new Response(null, { status: 503, headers: { 'cache-control': 'no-store' } });
	}
	if (!upstream.ok || !upstream.body) {
		return new Response(null, { status: upstream.status, headers: { 'cache-control': 'no-store', 'retry-after': upstream.headers.get('retry-after') ?? '10' } });
	}
	return new Response(upstream.body, {
		status: 200,
		headers: { 'content-type': 'text/event-stream', 'cache-control': 'no-store', 'x-accel-buffering': 'no', connection: 'keep-alive' }
	});
};
