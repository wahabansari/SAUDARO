import { describe, expect, it } from 'vitest';
import { cleanDecimal, parseEmails, plainDate, STATUS, PLAN_CODES } from './format';

describe('cleanDecimal', () => {
	it('keeps plain numbers', () => expect(cleanDecimal('1250.50')).toBe('1250.50'));
	it('reads a comma as the decimal point', () => expect(cleanDecimal('12,5')).toBe('12.5'));
	it('rejects mixed separators', () => expect(cleanDecimal('1,250.5')).toBe(''));
	it('returns empty for junk', () => expect(cleanDecimal('abc')).toBe(''));
});

describe('parseEmails', () => {
	it('splits on commas and spaces, lowercases, dedupes', () => {
		expect(parseEmails('A@x.com, a@x.com b@y.org').good).toEqual(['a@x.com', 'b@y.org']);
	});
	it('reports bad addresses', () => expect(parseEmails('nope, ok@x.com').bad).toEqual(['nope']));
	it('handles empty input', () => expect(parseEmails('   ')).toEqual({ good: [], bad: [] }));
});

describe('plainDate', () => {
	it('does not shift the day across time zones', () => expect(plainDate('2026-03-01')).toContain('1'));
	it('is empty for null', () => expect(plainDate(null)).toBe(''));
});

describe('status maps', () => {
	it('knows every invoice state', () => {
		for (const s of ['draft', 'sent', 'viewed', 'accepted', 'paid', 'overdue', 'expired', 'void']) expect(STATUS[s]).toBeTruthy();
	});
	it('treats the plan error codes as limit dialogs', () => {
		for (const c of ['PLAN_LIMIT', 'PLAN_FEATURE', 'LISTING_LIMIT', 'SEAT_LIMIT']) expect(PLAN_CODES.has(c)).toBe(true);
	});
});
