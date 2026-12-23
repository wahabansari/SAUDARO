import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { callApi, type SessionPayload } from '$lib/server/api';
import { setSession } from '$lib/server/session';
import { failFrom, failInvalid } from '$lib/server/respond';
import { fieldErrors, forgotSchema } from '$lib/schemas/auth';

export const load: PageServerLoad = ({ url }) => ({ token: url.searchParams.get('token_hash') ?? '' });

export const actions: Actions = {
	// The link only opens this page; the button posts it, so mail scanners cannot use the link up.
	confirm: async ({ request, cookies, getClientAddress, locals }) => {
		const form = await request.formData();
		const token = String(form.get('token') ?? '');
		try {
			const session = await callApi<SessionPayload>('/v1/auth/verify-email', {
				body: { token_hash: token },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
			setSession(cookies, session, true);
		} catch (e) {
			return failFrom(e, { token, expired: true });
		}
		redirect(303, '/account/profile?notice=welcome');
	},

	resend: async ({ request, getClientAddress, locals }) => {
		const form = await request.formData();
		const parsed = forgotSchema.safeParse({ email: String(form.get('email') ?? '') });
		if (!parsed.success) return failInvalid(fieldErrors(parsed.error), { expired: true });
		try {
			await callApi('/v1/auth/resend-verification', {
				body: { email: parsed.data.email },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			return failFrom(e, { expired: true });
		}
		return { resent: true, email: parsed.data.email, expired: true };
	}
};
