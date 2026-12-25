import type { Actions } from './$types';
import { callApi } from '$lib/server/api';
import { failFrom, failInvalid, type FieldMap } from '$lib/server/respond';
import { fieldErrors, forgotSchema, signupStep1, signupStep2, withScheme } from '$lib/schemas/auth';

const FIELDS: FieldMap = {
	full_name: 'fullName',
	job_title: 'jobTitle',
	company_name: 'company',
	registration_no: 'registration',
	accepted_terms: 'terms'
};
const text = (form: FormData, key: string) => String(form.get(key) ?? '');
const orNull = (value: string) => (value.trim() === '' ? undefined : value.trim());

export const actions: Actions = {
	signup: async ({ request, getClientAddress, locals }) => {
		const form = await request.formData();
		const one = signupStep1.safeParse({
			role: text(form, 'role'),
			fullName: text(form, 'fullName'),
			jobTitle: text(form, 'jobTitle'),
			email: text(form, 'email'),
			phone: text(form, 'phone'),
			password: text(form, 'password')
		});
		const two = signupStep2.safeParse({
			company: text(form, 'company'),
			country: text(form, 'country'),
			city: text(form, 'city'),
			registration: text(form, 'registration'),
			website: text(form, 'website'),
			terms: form.get('terms') === 'on'
		});
		if (!one.success || !two.success) {
			return failInvalid({
				...(one.success ? {} : fieldErrors(one.error)),
				...(two.success ? {} : fieldErrors(two.error))
			});
		}
		const a = one.data;
		const b = two.data;
		try {
			await callApi('/v1/auth/signup', {
				body: {
					role: a.role,
					full_name: a.fullName,
					email: a.email,
					password: a.password,
					company_name: b.company,
					country: b.country,
					accepted_terms: true,
					job_title: orNull(a.jobTitle),
					phone: orNull(a.phone),
					city: orNull(b.city),
					website: orNull(withScheme(b.website)),
					registration_no: orNull(b.registration),
					// Only set when the person ticked "I want to keep this password" after the warning.
					allow_weak_password: form.get('weakOk') === 'on'
				},
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			return failFrom(e, {}, FIELDS);
		}
		// Same answer whether or not the email already has an account.
		return { done: true, email: a.email };
	},

	/** Asked on the first step: has this password leaked? If the check cannot run, the answer is "not known" and sign-up goes on. */
	check: async ({ request, getClientAddress, locals }) => {
		const password = text(await request.formData(), 'password');
		if (password.length < 12 || password.length > 128) return { breached: false };
		try {
			const out = await callApi<{ breached: boolean }>('/v1/auth/password-check', {
				body: { password },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
			return { breached: out.breached === true };
		} catch {
			return { breached: false };
		}
	},

	resend: async ({ request, getClientAddress, locals }) => {
		const form = await request.formData();
		const parsed = forgotSchema.safeParse({ email: text(form, 'email') });
		if (!parsed.success) return failInvalid(fieldErrors(parsed.error));
		try {
			await callApi('/v1/auth/resend-verification', {
				body: { email: parsed.data.email },
				ip: getClientAddress(),
				requestId: locals.requestId
			});
		} catch (e) {
			return failFrom(e, { done: true, email: parsed.data.email });
		}
		return { done: true, resent: true, email: parsed.data.email };
	}
};
