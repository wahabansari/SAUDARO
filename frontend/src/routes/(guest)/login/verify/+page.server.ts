import { fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { ApiError, callApi, type SessionPayload } from '$lib/server/api';
import { clearPending, readPending, setSession } from '$lib/server/session';
import { safeNext } from '$lib/server/next';
import { failFrom } from '$lib/server/respond';

export const load: PageServerLoad = ({ cookies, url }) => {
	// Nobody who has not just passed the password step belongs here.
	if (!readPending(cookies)) redirect(303, `/login?next=${encodeURIComponent(safeNext(url.searchParams.get('next')))}`);
	return {};
};

export const actions: Actions = {
	verify: async ({ request, cookies, url, getClientAddress, locals }) => {
		const pending = readPending(cookies);
		if (!pending) redirect(303, '/login');
		const code = String((await request.formData()).get('code') ?? '').replace(/\D/g, '');
		if (code.length !== 6) return fail(422, { message: 'That code did not work. Enter the 6 digits from your app.', code: 'MFA_CODE_INVALID', retryAfter: null as number | null });
		let session: SessionPayload;
		try {
			session = await callApi<SessionPayload>('/v1/security/mfa/verify', {
				body: { code },
				token: pending.access,
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			if (e instanceof ApiError && e.status === 401) {
				clearPending(cookies);
				redirect(303, '/login?notice=expired');
			}
			return failFrom(e);
		}
		clearPending(cookies);
		setSession(cookies, session, pending.keep);
		redirect(303, safeNext(url.searchParams.get('next')));
	}
};
