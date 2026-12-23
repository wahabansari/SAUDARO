import { redirect } from '@sveltejs/kit';
import type { LayoutServerLoad } from './$types';
import { callApi } from '$lib/server/api';
import { readTokens } from '$lib/server/session';

export interface Me {
	profile: { id: string; email: string | null; full_name: string; display_currency: string };
	company: { id: string; legal_name: string; status: string } | null;
	role: string | null;
}

export const load: LayoutServerLoad = async ({ locals, url, cookies, setHeaders }) => {
	setHeaders({ 'cache-control': 'no-store' });
	if (!locals.signedIn) redirect(303, `/login?next=${encodeURIComponent(url.pathname)}`);
	const { access } = readTokens(cookies);
	const me = await callApi<Me>('/v1/me', { token: access, requestId: locals.requestId });
	return { me };
};
