import { describe, expect, it } from 'vitest';
import { safeNext } from './next';

describe('safeNext', () => {
	it('keeps own routes', () => {
		expect(safeNext('/account/team')).toBe('/account/team');
	});
	it('keeps the Module 4 to 6 routes and the calculator query', () => {
		expect(safeNext('/tools/landed-cost?hs=1006.30')).toBe('/tools/landed-cost?hs=1006.30');
		expect(safeNext('/orders/123e4567-e89b-12d3-a456-426614174000/payments')).toBe('/orders/123e4567-e89b-12d3-a456-426614174000/payments');
		expect(safeNext('/invoices')).toBe('/invoices');
		expect(safeNext('/orders/abc')).toBe('/account/profile');
	});
	it.each(['//evil.com', 'https://evil.com', '/\\evil.com', '/account/../x', 'javascript:alert(1)', '/unknown', ''])(
		'rejects %s',
		(v) => {
			expect(safeNext(v)).toBe('/account/profile');
		}
	);
});
