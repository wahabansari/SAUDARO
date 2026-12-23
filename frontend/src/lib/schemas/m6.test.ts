import { describe, expect, it } from 'vitest';
import { estimateNameSchema, fileProblem, ticketSchema } from './m6';

const ok = { name: 'Aisha Khan', email: 'a@b.co', topic: 'order', linked_ref: '', message: 'My order has not arrived yet.' };
describe('ticketSchema', () => {
	it('accepts a valid ticket', () => expect(ticketSchema.safeParse(ok).success).toBe(true));
	it('rejects bad fields with the doc messages', () => {
		const r = ticketSchema.safeParse({ ...ok, name: 'A', email: 'nope', topic: 'x', message: 'short', linked_ref: '<b>' });
		expect(r.success).toBe(false);
		const msgs = r.success ? [] : r.error.issues.map((i) => i.message);
		expect(msgs).toEqual(expect.arrayContaining(['Enter your name', 'Enter a valid email address', 'Choose a topic', 'Write at least 10 characters', 'Use letters and numbers only']));
	});
	it('rejects a line break in the name', () => expect(ticketSchema.safeParse({ ...ok, name: 'A\nB' }).success).toBe(false));
});
describe('fileProblem', () => {
	it('checks type, size, count and total', () => {
		expect(fileProblem({ type: 'application/pdf', size: 1000 }, 0, 0)).toBeNull();
		expect(fileProblem({ type: 'application/zip', size: 1000 }, 0, 0)).toBe('This file type is not allowed');
		expect(fileProblem({ type: 'application/pdf', size: 11 * 1024 * 1024 }, 0, 0)).toBe('This file is larger than 10 MB');
		expect(fileProblem({ type: 'application/pdf', size: 1 }, 5, 0)).toBe('You can add up to 5 files');
		expect(fileProblem({ type: 'application/pdf', size: 9 * 1024 * 1024 }, 3, 20 * 1024 * 1024)).toBe('You can add up to 25 MB together');
	});
});
describe('estimateNameSchema', () => {
	it('needs 1 to 80 characters', () => {
		expect(estimateNameSchema.safeParse('Rice to Jebel Ali').success).toBe(true);
		expect(estimateNameSchema.safeParse('  ').success).toBe(false);
		expect(estimateNameSchema.safeParse('x'.repeat(81)).success).toBe(false);
	});
});
