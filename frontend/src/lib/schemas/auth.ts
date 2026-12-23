import { z } from 'zod';

export const email = z
	.string()
	.trim()
	.toLowerCase()
	.min(1, 'Enter your email address.')
	.max(254, 'That email address is too long.')
	.pipe(z.email('Enter a valid email address, like name@company.com.'));

export const newPassword = z
	.string()
	.min(12, 'Use at least 12 characters.')
	.max(128, 'Use 128 characters or fewer.');

export const loginSchema = z.object({
	email,
	password: z.string().min(1, 'Enter your password.').max(128, 'That password is too long.'),
	keep: z.boolean()
});

export const forgotSchema = z.object({ email });

export const resetSchema = z
	.object({ password: newPassword, confirm: z.string() })
	.refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'The passwords do not match.' });

export const signupStep1 = z.object({
	role: z.enum(['importer', 'exporter', 'both'], { error: 'Choose how you will use Saudaro.' }),
	fullName: z.string().trim().min(1, 'Enter your full name.').max(120, 'Use 120 characters or fewer.'),
	jobTitle: z.string().trim().max(120, 'Use 120 characters or fewer.'),
	email,
	phone: z
		.string()
		.trim()
		.refine((v) => v === '' || /^[0-9+ ]{7,20}$/.test(v), 'Use digits, spaces and + only (7 to 20 characters).'),
	password: newPassword
});

export const signupStep2 = z.object({
	company: z.string().trim().min(2, 'Enter your company legal name.').max(200, 'Use 200 characters or fewer.'),
	country: z.string().regex(/^[A-Z]{2}$/, 'Choose a country.'),
	city: z.string().trim().max(100, 'Use 100 characters or fewer.'),
	registration: z
		.string()
		.trim()
		.refine((v) => v === '' || /^[A-Za-z0-9 \-/]{2,50}$/.test(v), 'Use letters, digits, spaces, dash or slash.'),
	website: z
		.string()
		.trim()
		.max(300, 'Use 300 characters or fewer.')
		.refine((v) => v === '' || /^https?:\/\/\S+\.\S+$/.test(withScheme(v)), 'Enter a valid website address.'),
	terms: z.literal(true, { error: 'Please accept the terms to continue.' })
});

/** `example.com` becomes `https://example.com`. */
export function withScheme(value: string): string {
	const v = value.trim();
	return v === '' || /^https?:\/\//i.test(v) ? v : `https://${v}`;
}

export type FieldErrors = Record<string, string>;

/** First message per field, from a Zod error. */
export function fieldErrors(error: z.ZodError): FieldErrors {
	const out: FieldErrors = {};
	for (const issue of error.issues) {
		const key = String(issue.path[0] ?? '_');
		if (!(key in out)) out[key] = issue.message;
	}
	return out;
}
