import { describe, expect, it } from 'vitest';
import { fieldErrors, loginSchema, resetSchema, signupStep2, withScheme } from './auth';

describe('auth schemas', () => {
	it('lower-cases and trims the email', () => {
		const r = loginSchema.parse({ email: '  Amina@Example.COM ', password: 'x', keep: true });
		expect(r.email).toBe('amina@example.com');
	});
	it('reports one message per field', () => {
		const r = loginSchema.safeParse({ email: 'nope', password: '', keep: false });
		expect(r.success).toBe(false);
		if (!r.success) expect(Object.keys(fieldErrors(r.error)).sort()).toEqual(['email', 'password']);
	});
	it('requires twelve characters and a matching confirmation', () => {
		expect(resetSchema.safeParse({ password: 'short', confirm: 'short' }).success).toBe(false);
		const r = resetSchema.safeParse({ password: 'long-enough-pass', confirm: 'different-pass-1' });
		expect(r.success).toBe(false);
	});
	it('adds https to a bare website and checks terms', () => {
		expect(withScheme('example.com')).toBe('https://example.com');
		const ok = signupStep2.safeParse({
			company: 'Khan Traders',
			country: 'PK',
			city: '',
			registration: '',
			website: 'khan.example.com',
			terms: true
		});
		expect(ok.success).toBe(true);
		expect(signupStep2.safeParse({ company: 'Khan', country: 'PK', city: '', registration: '', website: '', terms: false }).success).toBe(false);
	});
});
