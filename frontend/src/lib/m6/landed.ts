/** Landed cost form rules (design doc 7.1). The browser checks for comfort; the server decides.
 * There is no money maths here: the page shows only what POST /calculate returns. */
import type { CalcInputs, CalcResult, IncotermRow, LineKey, Port } from './types';
import { dayText } from './text';

export interface LandedState {
	productName: string;
	hsCode: string;
	quantity: string;
	unit: string;
	price: string;
	priceCurrency: string;
	incoterm: string;
	originPort: Port | null;
	destinationPort: Port | null;
	containerType: string;
	containers: string;
	freight: string;
	freightCurrency: string;
	freightMode: 'total' | 'per_container';
	insurancePct: string;
	localCharges: string;
	localCurrency: string;
	dutyPct: string;
	taxPct: string;
	includedTransport: string;
	showIn: string;
}

export const DEFAULT_INSURANCE = '0.3';

export function emptyState(showIn = 'USD'): LandedState {
	return {
		productName: '', hsCode: '', quantity: '', unit: 'tonne', price: '', priceCurrency: 'USD', incoterm: 'FOB',
		originPort: null, destinationPort: null, containerType: '', containers: '', freight: '', freightCurrency: 'USD',
		freightMode: 'total', insurancePct: DEFAULT_INSURANCE, localCharges: '', localCurrency: 'USD', dutyPct: '', taxPct: '',
		includedTransport: '', showIn
	};
}

/** Counts the fields a person filled, for the reset confirmation. */
export function filledCount(s: LandedState): number {
	const base = emptyState(s.showIn);
	const keys: Array<keyof LandedState> = ['productName', 'hsCode', 'quantity', 'price', 'containers', 'freight', 'localCharges', 'dutyPct', 'taxPct', 'includedTransport'];
	let n = keys.filter((k) => s[k] !== base[k]).length;
	if (s.originPort) n++;
	if (s.destinationPort) n++;
	return n;
}

/** What the Incoterm rule switches off. */
export interface Active { freight: boolean; insurance: boolean; duty: boolean; tax: boolean; local: boolean }
export function activeFields(term: IncotermRow | undefined): Active {
	if (!term) return { freight: true, insurance: true, duty: true, tax: true, local: true };
	const dutyPaidBySeller = term.rule.import_taxes_by === 'seller';
	return {
		freight: term.rule.freight_by !== 'seller',
		insurance: term.rule.insurance_by !== 'seller',
		duty: !dutyPaidBySeller,
		tax: !dutyPaidBySeller,
		local: !dutyPaidBySeller && term.rule.local_charges
	};
}

const AMOUNT = /^\d{1,12}(\.\d{1,4})?$/;
const PERCENT = /^\d{1,3}(\.\d{1,3})?$/;
const num = (v: string): number => Number(v);

export type Errors = Partial<Record<keyof LandedState, string>>;

/** Turns what was typed into a request, or says which fields are not ready. `ready` is false while a required field is empty. */
export function buildPayload(s: LandedState, term: IncotermRow | undefined): { payload: CalcInputs | null; errors: Errors; ready: boolean } {
	const errors: Errors = {};
	const on = activeFields(term);
	const t = (v: string) => v.trim();

	if (t(s.productName).length > 120) errors.productName = 'Use up to 120 characters';
	const hs = t(s.hsCode).replace(/[.\s]/g, '');
	if (hs && !/^\d{6}$/.test(hs)) errors.hsCode = 'An HS code has 6 digits, like 1006.30';
	const qty = t(s.quantity);
	if (qty && !(AMOUNT.test(qty) && num(qty) > 0 && num(qty) <= 1_000_000_000)) errors.quantity = 'Enter a quantity above 0';
	const price = t(s.price);
	if (price && !(AMOUNT.test(price) && num(price) > 0)) errors.price = 'Enter a price above 0';
	if (t(s.containers) && !(/^\d{1,5}$/.test(t(s.containers)) && num(t(s.containers)) >= 1 && num(t(s.containers)) <= 10_000)) errors.containers = 'Enter a whole number';
	for (const [key, v] of [['freight', s.freight], ['localCharges', s.localCharges]] as const) {
		if (t(v) && !AMOUNT.test(t(v))) errors[key] = 'Enter 0 or more';
	}
	const ins = t(s.insurancePct);
	if (ins && !(PERCENT.test(ins) && num(ins) <= 5)) errors.insurancePct = 'Use a number from 0 to 5';
	const duty = t(s.dutyPct);
	if (duty && !(PERCENT.test(duty) && num(duty) <= 200)) errors.dutyPct = 'Use a number from 0 to 200';
	const tax = t(s.taxPct);
	if (tax && !(PERCENT.test(tax) && num(tax) <= 100)) errors.taxPct = 'Use a number from 0 to 100';
	const inc = t(s.includedTransport);
	if (inc && !AMOUNT.test(inc)) errors.includedTransport = 'This cannot be more than the goods';
	if (inc && price && qty && AMOUNT.test(inc) && AMOUNT.test(price) && AMOUNT.test(qty) && num(inc) > num(price) * num(qty)) {
		errors.includedTransport = 'This cannot be more than the goods';
	}

	const ready = !!(qty && price && s.unit && s.incoterm && s.destinationPort && s.showIn);
	if (!ready || Object.keys(errors).length) return { payload: null, errors, ready };

	const payload: CalcInputs = {
		quantity: qty,
		unit: s.unit,
		unit_price: { amount: price, currency: s.priceCurrency },
		incoterm: s.incoterm,
		destination_port: s.destinationPort?.unlocode,
		show_in: s.showIn
	};
	if (t(s.productName)) payload.product_name = t(s.productName);
	if (hs) payload.hs_code = hs;
	if (s.originPort) payload.origin_port = s.originPort.unlocode;
	if (s.containerType) payload.container_type = s.containerType;
	if (t(s.containers)) payload.containers = num(t(s.containers));
	if (on.freight && t(s.freight)) payload.freight = { amount: t(s.freight), currency: s.freightCurrency, mode: s.freightMode };
	if (on.insurance && ins) payload.insurance_pct = ins;
	if (on.local && t(s.localCharges)) payload.local_charges = { amount: t(s.localCharges), currency: s.localCurrency };
	if (on.duty && duty) payload.duty_pct = duty;
	if (on.tax && tax) payload.tax_pct = tax;
	if (inc) payload.included_transport = inc;
	return { payload, errors, ready };
}

/** Fills the form back from a saved estimate. Port names are not stored, so only the code is kept for the pickers. */
export function stateFromInputs(i: CalcInputs, ports: { origin: Port | null; destination: Port | null }): LandedState {
	return {
		productName: i.product_name ?? '', hsCode: i.hs_code ?? '', quantity: i.quantity, unit: i.unit, price: i.unit_price.amount,
		priceCurrency: i.unit_price.currency, incoterm: i.incoterm, originPort: ports.origin, destinationPort: ports.destination,
		containerType: i.container_type ?? '', containers: i.containers ? String(i.containers) : '', freight: i.freight?.amount ?? '',
		freightCurrency: i.freight?.currency ?? i.unit_price.currency, freightMode: i.freight?.mode ?? 'total',
		insurancePct: i.insurance_pct ?? DEFAULT_INSURANCE, localCharges: i.local_charges?.amount ?? '',
		localCurrency: i.local_charges?.currency ?? i.unit_price.currency, dutyPct: i.duty_pct ?? '', taxPct: i.tax_pct ?? '',
		includedTransport: i.included_transport ?? '', showIn: i.show_in
	};
}

/** Server field paths to the form fields (design doc 7.1). */
export const FIELD_MAP: Record<string, keyof LandedState> = {
	product_name: 'productName', hs_code: 'hsCode', quantity: 'quantity', unit: 'unit', 'unit_price.amount': 'price',
	'unit_price.currency': 'priceCurrency', incoterm: 'incoterm', destination_port: 'destinationPort', origin_port: 'originPort',
	container_type: 'containerType', containers: 'containers', 'freight.amount': 'freight', 'freight.currency': 'freightCurrency',
	insurance_pct: 'insurancePct', 'local_charges.amount': 'localCharges', 'local_charges.currency': 'localCurrency',
	duty_pct: 'dutyPct', tax_pct: 'taxPct', included_transport: 'includedTransport', show_in: 'showIn'
};
export function mapFieldErrors(raw: Record<string, string>): Errors {
	const out: Errors = {};
	for (const [path, msg] of Object.entries(raw)) {
		const key = FIELD_MAP[path.replace(/^body\./, '')];
		if (key) out[key] = msg;
	}
	return out;
}

export const LINE_LABEL: Record<LineKey, string> = {
	goods: 'Goods', freight: 'Freight', insurance: 'Insurance', duty: 'Import duty', tax: 'Tax', local: 'Local charges'
};

/** The small text under a line, made from the API fields. */
export function lineNote(line: { key: LineKey; rate_pct?: string }, basis: string): string {
	if (line.key === 'duty' && line.rate_pct) return `${line.rate_pct} percent of customs value (${basis})`;
	if (line.key === 'tax' && line.rate_pct) return `${line.rate_pct} percent of customs value plus duty`;
	if (line.key === 'insurance' && line.rate_pct) return `${line.rate_pct} percent of goods plus freight`;
	return '';
}

export function warningText(code: string, ctx: { term: string; country: string; checkedOn: string | null }): string {
	switch (code) {
		case 'LINE_INCLUDED_IN_PRICE':
			return `Some lines are already in the supplier price with ${ctx.term}, so they are not added.`;
		case 'DUTY_OVERRIDDEN':
			return 'You are using your own duty rate.';
		case 'TAX_OVERRIDDEN':
			return 'You are using your own tax rate.';
		case 'FOB_BASIS_ESTIMATE':
			return `${ctx.country || 'This country'} values goods without freight. Enter the freight and insurance already in the price for a closer estimate.`;
		case 'RATES_STALE':
			return `Duty rates were last checked on ${dayText(ctx.checkedOn) || 'an earlier date'}. Confirm with your customs agent.`;
		case 'FX_STALE':
			return 'Exchange rates are more than 3 days old.';
		default:
			return '';
	}
}

/** The compare box text. Nothing is shown when the markup is 0 or missing. */
export function compareText(result: CalcResult, price: string, unit: string): string | null {
	const m = result.markup_pct;
	if (!m || Number(m) === 0) return null;
	return `Your supplier price is ${price} per ${unit}. The real cost to you is ${m} percent higher once freight, duty and tax are added.`;
}

/** A code the page shows for API errors in the calculator. */
export function calcErrorText(code: string, message: string): string {
	switch (code) {
		case 'FX_UNAVAILABLE':
			return 'Exchange rates are not available now. Try again later.';
		case 'HS_NOT_FOUND':
			return 'This code is not in our list. Check the digits.';
		case 'RATES_REQUIRED':
			return 'We have no rate for this code and country. Enter it yourself.';
		case 'AUTH_RATE_LIMITED':
		case 'RATE_LIMITED':
			return 'Too many requests. Try again in a moment.';
		default:
			return message || 'We could not calculate this now. Try again.';
	}
}
