import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { ApiError, callApi } from '$lib/server/api';
import { failFrom, failInvalid } from '$lib/server/respond';
import { newPassword } from '$lib/schemas/auth';
import { z } from 'zod';

interface Preview {
	company_name: string;
	email: string;
	role: string;
	account_exists: boolean;
}

export const load: PageServerLoad = async ({ url, getClientAddress, locals }) => {
	const token = url.searchParams.get('token') ?? '';
	if (token.length < 16) return { token, gone: true as const };
	try {
		const preview = await callApi<Preview>(`/v1/invitations/preview?token=${encodeURIComponent(token)}`, {
			ip: getClientAddress(),
			requestId: locals.requestId
		});
		return { token, gone: false as const, preview };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 410 || e.status === 422)) return { token, gone: true as const };
		if (e instanceof ApiError && e.status === 429) return { token, gone: false as const, limited: e.message };
		throw e;
	}
};

const newPerson = z.object({
	fullName: z.string().trim().min(1, 'Enter your full name.').max(120),
	password: newPassword,
	terms: z.literal(true, { error: 'Please accept the terms to continue.' })
});

export const actions: Actions = {
	default: async ({ request, getClientAddress, locals }) => {
		const form = await request.formData();
		const token = String(form.get('token') ?? '');
		const exists = form.get('exists') === '1';
		const body: Record<string, unknown> = { token };
		if (!exists) {
			const r = newPerson.safeParse({
				fullName: String(form.get('fullName') ?? ''),
				password: String(form.get('password') ?? ''),
				terms: form.get('terms') === 'on'
			});
			if (!r.success) {
				const errs: Record<string, string> = {};
				for (const i of r.error.issues) errs[String(i.path[0])] ??= i.message;
				return failInvalid(errs);
			}
			Object.assign(body, { full_name: r.data.fullName, password: r.data.password, accepted_terms: true });
		}
		try {
			await callApi('/v1/invitations/accept', { body, ip: getClientAddress(), requestId: locals.requestId });
		} catch (e) {
			return failFrom(e, {}, { full_name: 'fullName', accepted_terms: 'terms' });
		}
		redirect(303, '/login?notice=invite-accepted');
	}
};
