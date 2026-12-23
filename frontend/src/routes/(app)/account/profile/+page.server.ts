import { redirect } from '@sveltejs/kit';
import type { Actions } from './$types';
import { callApi } from '$lib/server/api';
import { clearSession, readTokens } from '$lib/server/session';

export const actions: Actions = {
	logout: async ({ cookies, locals, url }) => {
		const { access } = readTokens(cookies);
		try {
			await callApi('/v1/auth/logout', { body: { scope: 'local' }, token: access, requestId: locals.requestId });
		} catch {
			// The cookies are cleared either way.
		}
		clearSession(cookies);
		redirect(303, url.searchParams.get('to') === 'login' ? '/login' : '/login');
	}
};
