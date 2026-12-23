import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { ApiError, callApi, type SessionPayload } from '$lib/server/api';
import { setSession } from '$lib/server/session';
import { failFrom, failInvalid } from '$lib/server/respond';
import { fieldErrors, resetSchema } from '$lib/schemas/auth';

export const load: PageServerLoad = ({ url }) => ({ token: url.searchParams.get('token_hash') ?? '' });

export const actions: Actions = {
	default: async ({ request, cookies, getClientAddress, locals }) => {
		const form = await request.formData();
		const token = String(form.get('token') ?? '');
		const parsed = resetSchema.safeParse({
			password: String(form.get('password') ?? ''),
			confirm: String(form.get('confirm') ?? '')
		});
		if (!parsed.success) return failInvalid(fieldErrors(parsed.error), { token });
		try {
			const session = await callApi<SessionPayload>('/v1/auth/reset-password', {
				body: { token_hash: token, new_password: parsed.data.password },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
			setSession(cookies, session, true);
		} catch (e) {
			if (e instanceof ApiError && e.code === 'AUTH_LINK_INVALID') {
				return failFrom(e, { token, expired: true });
			}
			return failFrom(e, { token }, { new_password: 'password' });
		}
		redirect(303, '/account/profile?notice=password-reset');
	}
};
