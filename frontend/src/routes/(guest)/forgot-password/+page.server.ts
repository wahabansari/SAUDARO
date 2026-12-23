import type { Actions } from './$types';
import { callApi } from '$lib/server/api';
import { failFrom, failInvalid } from '$lib/server/respond';
import { fieldErrors, forgotSchema } from '$lib/schemas/auth';

export const actions: Actions = {
	default: async ({ request, getClientAddress, locals }) => {
		const form = await request.formData();
		const parsed = forgotSchema.safeParse({ email: String(form.get('email') ?? '') });
		if (!parsed.success) return failInvalid(fieldErrors(parsed.error), { email: String(form.get('email') ?? '') });
		try {
			await callApi('/v1/auth/forgot-password', {
				body: { email: parsed.data.email },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			return failFrom(e, { email: parsed.data.email });
		}
		// The same answer whether or not the address has an account.
		return { sent: true, email: parsed.data.email };
	}
};
