import { isRedirect, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { callApi, type SessionPayload } from '$lib/server/api';
import { setGate, setPending, setSession } from '$lib/server/session';
import { safeNext } from '$lib/server/next';
import { failFrom, failInvalid } from '$lib/server/respond';
import { fieldErrors, forgotSchema, loginSchema } from '$lib/schemas/auth';

export const load: PageServerLoad = ({ url }) => ({
	notice: url.searchParams.get('notice')
});

export const actions: Actions = {
	login: async ({ request, cookies, url, getClientAddress, locals }) => {
		const form = await request.formData();
		const input = {
			email: String(form.get('email') ?? ''),
			password: String(form.get('password') ?? ''),
			keep: form.get('keep') === 'on'
		};
		const parsed = loginSchema.safeParse(input);
		if (!parsed.success) return failInvalid(fieldErrors(parsed.error), { email: input.email });
		try {
			const session = await callApi<SessionPayload>('/v1/auth/login', {
				body: { email: parsed.data.email, password: parsed.data.password },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
			if (session.mfa === 'required') {
				// Password was right, but there is no session yet: the code comes first.
				setPending(cookies, session.access_token, parsed.data.keep);
				redirect(303, `/login/verify?next=${encodeURIComponent(safeNext(url.searchParams.get('next')))}`);
			}
			setSession(cookies, session, parsed.data.keep);
			if (session.mfa === 'setup') {
				// This role must have two-step on. They may look around, but the API refuses sensitive actions until it is set up.
				setGate(cookies, true);
				redirect(303, '/account/security?setup=1');
			}
		} catch (e) {
			if (isRedirect(e)) throw e;
			return failFrom(e, { email: parsed.data.email });
		}
		redirect(303, safeNext(url.searchParams.get('next')));
	},

	resend: async ({ request, getClientAddress, locals }) => {
		const form = await request.formData();
		const parsed = forgotSchema.safeParse({ email: String(form.get('email') ?? '') });
		if (!parsed.success) return failInvalid(fieldErrors(parsed.error));
		try {
			await callApi('/v1/auth/resend-verification', {
				body: { email: parsed.data.email },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			return failFrom(e, { email: parsed.data.email });
		}
		return { resent: true, email: parsed.data.email };
	}
};
