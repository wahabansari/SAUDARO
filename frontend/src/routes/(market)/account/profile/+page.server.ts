import { redirect } from '@sveltejs/kit';
import type { Actions } from './$types';
import { callApi } from '$lib/server/api';
import { clearSession, readTokens } from '$lib/server/session';

async function end(scope: 'local' | 'global', ctx: Parameters<Actions[string]>[0]) {
	const { access } = readTokens(ctx.cookies);
	try {
		await callApi('/v1/auth/logout', { body: { scope }, token: access, requestId: ctx.locals.requestId });
	} catch {
		// The cookies are cleared either way.
	}
	clearSession(ctx.cookies);
}

export const actions: Actions = {
	logout: async (ctx) => {
		await end('local', ctx);
		redirect(303, '/login');
	},
	logoutAll: async (ctx) => {
		await end('global', ctx);
		redirect(303, '/login');
	}
};
