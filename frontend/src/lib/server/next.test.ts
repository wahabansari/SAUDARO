import { describe, expect, it } from 'vitest';
import { safeNext } from './next';

describe('safeNext', () => {
	it('keeps own routes', () => {
		expect(safeNext('/account/team')).toBe('/account/team');
	});
	it.each(['//evil.com', 'https://evil.com', '/\\evil.com', '/account/../x', 'javascript:alert(1)', '/unknown', ''])(
		'rejects %s',
		(v) => {
			expect(safeNext(v)).toBe('/account/profile');
		}
	);
});
