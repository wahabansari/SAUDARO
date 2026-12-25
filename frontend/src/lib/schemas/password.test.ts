import { describe, expect, it } from 'vitest';
import { needsConfirmation, passwordScore, suggestPassword } from './password';

describe('suggestPassword', () => {
	it('is strong, long enough, and different every time', () => {
		const a = suggestPassword();
		expect(a).toHaveLength(18);
		expect(passwordScore(a)).toBe(4);
		expect(needsConfirmation(a)).toBe(false);
		expect(suggestPassword()).not.toBe(a);
	});
	it('has a lower case, upper case, digit and symbol every time', () => {
		for (let i = 0; i < 50; i++) {
			const p = suggestPassword();
			expect(p).toMatch(/[a-z]/);
			expect(p).toMatch(/[A-Z]/);
			expect(p).toMatch(/\d/);
			expect(p).toMatch(/[^A-Za-z0-9]/);
		}
	});
});

describe('needsConfirmation', () => {
	it('asks about weak and fair passwords', () => {
		expect(needsConfirmation('aaaaaaaaaaaaaa')).toBe(true);
		expect(needsConfirmation('abcdefghijklmnop')).toBe(true);
	});
	it('does not ask about a good password', () => expect(needsConfirmation('correct-Horse-battery-9')).toBe(false));
});

describe('passwordScore', () => {
	it('is zero below twelve characters', () => expect(passwordScore('Abc123!')).toBe(0));
	it('rates a repeated character as weak', () => expect(passwordScore('aaaaaaaaaaaaaa')).toBe(1));
	it('rates long mixed text higher', () => {
		expect(passwordScore('correct-Horse-battery-9')).toBeGreaterThanOrEqual(3);
	});
});
