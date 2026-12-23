import { describe, expect, it } from 'vitest';
import { activeFields, buildPayload, compareText, emptyState, mapFieldErrors, warningText } from './landed';
import { filterAmount, filterPercent } from './money';
import type { IncotermRow } from './types';

const term = (code: string, rule: Partial<IncotermRow['rule']>): IncotermRow => ({
	code, name: code, edition: '2020', group: 'F', sea_only: false, summary: '', good_for: '', risk_passes: '', stages: {},
	rule: { freight_by: 'buyer', insurance_by: 'buyer', import_taxes_by: 'buyer', local_charges: true, ...rule }
});
const port = { unlocode: 'AEJEA', name: 'Jebel Ali', country: 'AE', sea: true, air: false };
const filled = () => ({ ...emptyState('USD'), quantity: '100', price: '900', destinationPort: port, freight: '3800', localCharges: '1200', hsCode: '1006.30' });

describe('buildPayload', () => {
	it('is not ready until the required fields are filled', () => {
		expect(buildPayload(emptyState(), term('FOB', {})).payload).toBeNull();
	});
	it('builds the golden example request with strings only', () => {
		const { payload } = buildPayload(filled(), term('FOB', {}));
		expect(payload).toMatchObject({ quantity: '100', unit_price: { amount: '900', currency: 'USD' }, hs_code: '100630', freight: { amount: '3800', mode: 'total' }, insurance_pct: '0.3', destination_port: 'AEJEA' });
		expect(typeof payload?.quantity).toBe('string');
	});
	it('leaves out freight and insurance when the seller pays', () => {
		const { payload } = buildPayload(filled(), term('CIF', { freight_by: 'seller', insurance_by: 'seller' }));
		expect(payload?.freight).toBeUndefined();
		expect(payload?.insurance_pct).toBeUndefined();
	});
	it('leaves out duty, tax and local charges for DDP', () => {
		const s = { ...filled(), dutyPct: '5', taxPct: '5' };
		const { payload } = buildPayload(s, term('DDP', { import_taxes_by: 'seller' }));
		expect(payload?.duty_pct).toBeUndefined();
		expect(payload?.tax_pct).toBeUndefined();
		expect(payload?.local_charges).toBeUndefined();
		expect(activeFields(term('DDP', { import_taxes_by: 'seller' })).duty).toBe(false);
	});
	it('reports range errors with the doc messages', () => {
		const { errors, payload } = buildPayload({ ...filled(), quantity: '0', insurancePct: '9', dutyPct: '300', taxPct: '101' }, term('FOB', {}));
		expect(payload).toBeNull();
		expect(errors.quantity).toBe('Enter a quantity above 0');
		expect(errors.insurancePct).toBe('Use a number from 0 to 5');
		expect(errors.dutyPct).toBe('Use a number from 0 to 200');
		expect(errors.taxPct).toBe('Use a number from 0 to 100');
	});
	it('rejects a bad HS code and too much included transport', () => {
		expect(buildPayload({ ...filled(), hsCode: '12' }, undefined).errors.hsCode).toBe('An HS code has 6 digits, like 1006.30');
		expect(buildPayload({ ...filled(), includedTransport: '999999' }, undefined).errors.includedTransport).toBe('This cannot be more than the goods');
	});
});
describe('server errors and texts', () => {
	it('maps API paths to form fields', () => {
		expect(mapFieldErrors({ 'body.unit_price.amount': 'bad', duty_pct: 'no' })).toEqual({ price: 'bad', dutyPct: 'no' });
	});
	it('writes warning texts', () => {
		expect(warningText('DUTY_OVERRIDDEN', { term: 'FOB', country: '', checkedOn: null })).toBe('You are using your own duty rate.');
		expect(warningText('RATES_STALE', { term: 'FOB', country: 'AE', checkedOn: '2026-01-05' })).toContain('5 Jan 2026');
		expect(warningText('UNKNOWN', { term: '', country: '', checkedOn: null })).toBe('');
	});
	it('shows the compare box only when there is a markup', () => {
		const r = { markup_pct: '16.6' } as never;
		expect(compareText(r, '900', 'MT')).toContain('16.6 percent higher');
		expect(compareText({ markup_pct: '0' } as never, '900', 'MT')).toBeNull();
	});
});
describe('money input filters', () => {
	it('turns a comma into a dot and limits digits', () => {
		expect(filterAmount('1,5')).toBe('1.5');
		expect(filterAmount('1 000')).toBe('1000');
		expect(filterAmount('1234567890123')).toBe('123456789012');
		expect(filterAmount('1.234567')).toBe('1.2345');
		expect(filterAmount('1.2.3')).toBe('1.23');
		expect(filterAmount('abc')).toBe('');
	});
	it('limits percents', () => expect(filterPercent('12345.67891')).toBe('123.678'));
});
