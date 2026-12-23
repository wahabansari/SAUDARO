import { redirect } from '@sveltejs/kit';
import type { Actions } from './$types';
import { callApi, type SessionPayload } from '$lib/server/api';
import { clearPending, setGate, setSession } from '$lib/server/session';
import { failFrom, failInvalid } from '$lib/server/respond';

export const actions: Actions = {
	recover: async ({ request, cookies, getClientAddress, locals }) => {
		const form = await request.formData();
		const email = String(form.get('email') ?? '').trim().toLowerCase();
		const password = String(form.get('password') ?? '');
		const code = String(form.get('code') ?? '').trim();
		const errors: Record<string, string> = {};
		if (!/^\S+@\S+\.\S+$/.test(email)) errors.email = 'Enter your email address.';
		if (!password) errors.password = 'Enter your password.';
		if (!code) errors.code = 'Enter one of your recovery codes.';
		if (Object.keys(errors).length) return failInvalid(errors, { email });
		let session: SessionPayload;
		try {
			session = await callApi<SessionPayload>('/v1/auth/recovery', {
				body: { email, password, code },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			return failFrom(e, { email });
		}
		// A recovery code proves who you are and removes the lost app, so setup starts again at once.
		clearPending(cookies);
		setSession(cookies, session, true);
		setGate(cookies, true);
		redirect(303, '/account/security?setup=1&recovered=1');
	}
};
