import { describe, expect, it } from 'vitest';
import { contactPrefill, dayText, fill, hitHref, mailLink, matchesTerm, parseHs, phoneLink, safeHref, showHs, splitSnippet, whatsappLink } from './text';

describe('safeHref', () => {
	it('allows site paths and https only', () => {
		expect(safeHref('/help')).toBe('/help');
		expect(safeHref('https://example.com/x')).toBe('https://example.com/x');
		expect(safeHref('javascript:alert(1)')).toBeNull();
		expect(safeHref('//evil.com')).toBeNull();
		expect(safeHref('http://example.com')).toBeNull();
		expect(safeHref(undefined)).toBeNull();
	});
});
describe('splitSnippet', () => {
	it('splits on the API markers', () => {
		expect(splitSnippet('a [[b]] c')).toEqual([{ text: 'a ', hit: false }, { text: 'b', hit: true }, { text: ' c', hit: false }]);
	});
	it('never produces html', () => {
		expect(splitSnippet('<b>[[x]]</b>').map((p) => p.text).join('')).toBe('<b>x</b>');
	});
});
describe('hs codes', () => {
	it('parses six digits with or without a dot', () => {
		expect(parseHs('1006.30')).toBe('100630');
		expect(parseHs('100630')).toBe('100630');
		expect(parseHs('10063')).toBeNull();
		expect(parseHs('abc')).toBeNull();
		expect(parseHs(null)).toBeNull();
	});
	it('shows a dot', () => expect(showHs('100630')).toBe('1006.30'));
});
describe('dates and numbers', () => {
	it('formats a calendar day in UTC', () => expect(dayText('2026-12-01')).toBe('1 Dec 2026'));
	it('fills placeholders and says "a few" when missing', () => {
		expect(fill('in {dispute_open_days} days', { dispute_open_days: 7 })).toBe('in 7 days');
		expect(fill('in {dispute_open_days} days', undefined)).toBe('in a few days');
	});
});
describe('contact links', () => {
	it('builds strict links', () => {
		expect(whatsappLink('+971 50 123 4567')).toBe('https://wa.me/971501234567');
		expect(whatsappLink('abc')).toBeNull();
		expect(mailLink('a@b.co')).toBe('mailto:a@b.co');
		expect(mailLink('a b@c')).toBeNull();
		expect(phoneLink('+971 4 123')).toBe('tel:+9714123');
		expect(phoneLink('call me')).toBeNull();
	});
	it('checks the prefill values', () => {
		const p = contactPrefill(new URLSearchParams('topic=order&ref=ORD-2026-0042&error=req_8f2c1'));
		expect(p).toEqual({ topic: 'order', ref: 'ORD-2026-0042', error: 'req_8f2c1' });
		expect(contactPrefill(new URLSearchParams('topic=x&ref=%3Cb%3E&error=bad'))).toEqual({ topic: '', ref: '', error: '' });
	});
});
describe('search helpers', () => {
	it('maps API search paths to site paths', () => {
		expect(hitHref('/help/send-an-rfq')).toBe('/help/articles/send-an-rfq');
		expect(hitHref('/guides/glossary/fob')).toBe('/guides/glossary#term-fob');
		expect(hitHref('http://evil')).toBe('/help');
	});
	it('matches glossary terms by alias', () => {
		const t = { term: 'Letter of credit', aliases: ['L/C'], definition: 'A bank promise' };
		expect(matchesTerm(t, 'l/c')).toBe(true);
		expect(matchesTerm(t, 'zzz')).toBe(false);
	});
});
