import { describe, expect, it } from 'vitest';
import { activityText, cleanAmount, decimalsOf, dueText, formatMoney, taskText } from './format';

describe('money', () => {
	it('shows two decimals, and none for JPY', () => {
		expect(formatMoney('90500.00', 'USD')).toBe('USD 90,500.00');
		expect(formatMoney('1200', 'JPY')).toBe('JPY 1,200');
		expect(decimalsOf('JPY')).toBe(0);
	});
	it('reads a typed amount with a comma or a point', () => {
		expect(cleanAmount('1250,5', 'USD')).toBe('1250.50');
		expect(cleanAmount('1250.567', 'USD')).toBe('1250.56');
		expect(cleanAmount('1,250', 'JPY')).toBe('1');
		expect(cleanAmount('abc', 'USD')).toBe('');
		expect(cleanAmount('', 'USD')).toBe('');
	});
	it('keeps big amounts as the server wrote them when it cannot format them', () => {
		expect(formatMoney('', 'USD')).toBe('');
		expect(formatMoney('x', 'USD')).toBe('x');
	});
});

describe('due text', () => {
	const now = new Date('2026-12-23T10:00:00Z').getTime();
	it('says overdue, today and days left', () => {
		expect(dueText('2026-12-20T10:00:00Z', now).tone).toBe('bad');
		expect(dueText('2026-12-23T10:00:00Z', now).text).toBe('Due today');
		expect(dueText('2026-12-24T10:00:00Z', now).text).toBe('Due tomorrow');
		expect(dueText('2027-01-10T10:00:00Z', now).tone).toBe('');
		expect(dueText(null, now).text).toBe('');
	});
});

describe('words', () => {
	it('names tasks and activity', () => {
		expect(taskText('task.pay_step')).toBe('Pay the next step');
		expect(taskText('task.upload.bill_of_lading')).toBe('Upload the bill of lading');
		expect(activityText({ id: 1, kind: 'payment.confirmed', actor_side: 'seller', data: {}, at: '2026-12-23T10:00:00Z' })).toBe('Payment confirmed');
		expect(activityText({ id: 2, kind: 'document.uploaded', actor_side: 'seller', data: { code: 'packing_list' }, at: '2026-12-23T10:00:00Z' })).toBe('Packing list uploaded');
	});
});
