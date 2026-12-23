import { describe, expect, it } from 'vitest';
import { passwordScore } from './password';

describe('passwordScore', () => {
	it('is zero below twelve characters', () => expect(passwordScore('Abc123!')).toBe(0));
	it('rates a repeated character as weak', () => expect(passwordScore('aaaaaaaaaaaaaa')).toBe(1));
	it('rates long mixed text higher', () => {
		expect(passwordScore('correct-Horse-battery-9')).toBeGreaterThanOrEqual(3);
	});
});
