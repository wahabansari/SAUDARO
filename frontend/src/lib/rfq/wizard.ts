/** Pure logic of the Post RFQ wizard: empty draft, validation per step, and conversion to and from the API. */
import type { Draft, Rfq } from './types';
import { CURRENCIES } from './format';
import type { FieldErrors } from './client';

export const STEPS = ['Product', 'Quantity and schedule', 'Shipping and payment', 'Supplier requirements', 'Invoicing and billing'] as const;
export const DAY = 86_400_000;

export const isoDay = (offsetDays: number, from = Date.now()): string => {
	const d = new Date(from + offsetDays * DAY);
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

export const emptyDraft = (): Draft => ({
	product_name: '', category: '', hs_code: '', specs: '', quantity: '', unit: 'MT', target_price: '', target_currency: 'USD',
	target_visible: false, quotes_due: isoDay(14), delivery_by: '', sample_pref: 'none', dest_country: '', dest_port: '',
	incoterm: '', payment_terms: '', packaging: '', visibility: 'verified', required_certs: [], supplier_country: '',
	min_supplier_years: '', invite_slugs: [], billing_name: '', tax_no: '', billing_address: '', invoice_currency: 'USD'
});

export function fromRfq(r: Rfq): Draft {
	const due = r.quotes_due_at ? new Date(r.quotes_due_at) : null;
	return {
		...emptyDraft(),
		product_name: r.product_name ?? '', category: r.category?.slug ?? '', hs_code: r.hs_code ?? '', specs: r.specs ?? '',
		quantity: r.quantity ? String(Number(r.quantity)) : '', unit: r.unit ?? 'MT',
		target_price: r.target_price ? String(Number(r.target_price)) : '', target_currency: r.target_currency ?? 'USD',
		target_visible: r.target_visible, quotes_due: due ? isoDay(0, due.getTime()) : isoDay(14), delivery_by: r.delivery_by ?? '',
		sample_pref: r.sample_pref, dest_country: r.dest_country ?? '', dest_port: r.dest_port ?? '', incoterm: r.incoterm ?? '',
		payment_terms: r.payment_terms ?? '', packaging: r.packaging.join(', '), visibility: r.visibility,
		required_certs: [...r.required_certs], supplier_country: r.supplier_country ?? '',
		min_supplier_years: r.min_supplier_years ? String(r.min_supplier_years) : '', billing_name: r.billing_name ?? '',
		tax_no: '', billing_address: r.billing_address ?? '', invoice_currency: r.invoice_currency ?? 'USD'
	};
}

const num = (v: string): number => Number(v.replace(/,/g, ''));
const digits = (v: string): string => v.replace(/\D/g, '');
export const packagingList = (v: string): string[] => v.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);

/** Which step shows each API field, so a server error sends the user to the right step. */
export const FIELD_STEP: Record<string, number> = {
	product_name: 1, category: 1, hs_code: 1, specs: 1, attachments: 1,
	quantity: 2, unit: 2, target_price: 2, target_currency: 2, target_visible: 2, quotes_due_at: 2, delivery_by: 2, sample_pref: 2,
	dest_country: 3, dest_port: 3, incoterm: 3, payment_terms: 3, packaging: 3,
	visibility: 4, invites: 4, required_certs: 4, supplier_country: 4, min_supplier_years: 4,
	billing_name: 5, tax_no: 5, billing_address: 5, invoice_currency: 5
};
/** Draft field names to API names. */
const API_NAME: Record<string, string> = { quotes_due: 'quotes_due_at' };
export const apiName = (f: string): string => API_NAME[f] ?? f;
export const draftName = (f: string): string => (f === 'quotes_due_at' ? 'quotes_due' : f);

export function validateStep(step: number, d: Draft, opts: { hasChildren?: boolean } = {}): FieldErrors {
	const e: FieldErrors = {};
	if (step === 1) {
		if (d.product_name.trim().length < 5 || d.product_name.trim().length > 140) e.product_name = 'Use 5 to 140 characters.';
		if (!d.category || opts.hasChildren) e.category = 'Choose a category.';
		if (d.hs_code && !/^\d{6,10}$/.test(digits(d.hs_code))) e.hs_code = 'An HS code has 6 to 10 digits.';
		if (d.specs.trim().length < 10) e.specs = 'Describe what you need in at least 10 characters.';
		if (d.specs.length > 3000) e.specs = 'Up to 3000 characters.';
	}
	if (step === 2) {
		const q = num(d.quantity);
		if (!d.quantity || !(q > 0) || !/^\d+(\.\d{1,3})?$/.test(d.quantity.replace(/,/g, ''))) e.quantity = 'Enter a number above 0, up to 3 decimals.';
		if (!d.unit.trim()) e.unit = 'Choose a unit.';
		if (d.target_price && !(num(d.target_price) > 0)) e.target_price = 'Enter a price above 0, or leave it empty.';
		if (!CURRENCIES.includes(d.target_currency)) e.target_currency = 'Choose a currency.';
		const today = isoDay(0);
		if (!d.quotes_due) e.quotes_due_at = 'Choose a deadline.';
		else if (d.quotes_due <= today) e.quotes_due_at = 'Choose a day after today.';
		else if (d.quotes_due > isoDay(60)) e.quotes_due_at = 'Quotes can stay open for 60 days at most.';
		if (!d.delivery_by) e.delivery_by = 'Choose the date you need the goods.';
		else if (d.quotes_due && d.delivery_by <= d.quotes_due) e.delivery_by = 'Choose a date after the quotation deadline.';
		else if (d.delivery_by > isoDay(365)) e.delivery_by = 'Choose a date within 1 year.';
	}
	if (step === 3) {
		if (!d.dest_country) e.dest_country = 'Choose a country.';
		if (d.dest_port.trim().length < 2 || d.dest_port.trim().length > 80) e.dest_port = 'Use 2 to 80 characters.';
		if (!d.incoterm) e.incoterm = 'Choose an Incoterm.';
		if (!d.payment_terms.trim()) e.payment_terms = 'Say how you want to pay.';
		if (d.payment_terms.length > 200) e.payment_terms = 'Up to 200 characters.';
		if (d.packaging.length > 500) e.packaging = 'Up to 500 characters.';
		if (packagingList(d.packaging).length > 10) e.packaging = 'Up to 10 items.';
	}
	if (step === 4) {
		if (d.visibility === 'invited' && (d.invite_slugs.length < 1 || d.invite_slugs.length > 50)) e.invites = 'Invite 1 to 50 stores.';
	}
	if (step === 5) {
		if (d.billing_name.length > 140) e.billing_name = 'Up to 140 characters.';
		if (d.tax_no && (d.tax_no.trim().length < 2 || d.tax_no.length > 64)) e.tax_no = 'Use 2 to 64 characters.';
		if (d.billing_address.length > 400) e.billing_address = 'Up to 400 characters.';
	}
	return e;
}

/** The fields the server can take now. A field that does not validate yet stays on the screen only. */
export function toPayload(d: Draft, keys?: string[]): Record<string, unknown> {
	const out: Record<string, unknown> = {};
	const put = (k: string, v: unknown) => {
		if (!keys || keys.includes(k)) out[k] = v;
	};
	const text = (v: string) => (v.trim() === '' ? null : v.trim());
	if (d.product_name.trim().length >= 3) put('product_name', d.product_name.trim());
	put('category', d.category || null);
	put('hs_code', d.hs_code && /^\d{6,10}$/.test(digits(d.hs_code)) ? digits(d.hs_code) : null);
	put('specs', text(d.specs));
	if (/^\d+(\.\d{1,3})?$/.test(d.quantity.replace(/,/g, '')) && num(d.quantity) > 0) put('quantity', d.quantity.replace(/,/g, ''));
	if (d.unit.trim()) put('unit', d.unit.trim());
	put('target_price', num(d.target_price) > 0 ? String(num(d.target_price)) : null);
	put('target_currency', d.target_currency);
	put('target_visible', d.target_visible);
	if (/^\d{4}-\d{2}-\d{2}$/.test(d.quotes_due) && d.quotes_due > isoDay(0) && d.quotes_due <= isoDay(60)) {
		put('quotes_due_at', new Date(`${d.quotes_due}T23:59:00`).toISOString());
	}
	if (/^\d{4}-\d{2}-\d{2}$/.test(d.delivery_by) && d.delivery_by > d.quotes_due) put('delivery_by', d.delivery_by);
	put('sample_pref', d.sample_pref);
	put('incoterm', d.incoterm || null);
	put('payment_terms', text(d.payment_terms));
	put('dest_country', d.dest_country || null);
	put('dest_port', text(d.dest_port));
	put('packaging', packagingList(d.packaging).slice(0, 10).map((x) => x.slice(0, 60)));
	put('visibility', d.visibility);
	put('required_certs', d.required_certs);
	put('supplier_country', d.supplier_country || null);
	put('min_supplier_years', d.min_supplier_years ? Number(d.min_supplier_years) : null);
	put('billing_name', text(d.billing_name));
	if (d.tax_no.trim().length >= 2) put('tax_no', d.tax_no.trim());
	put('billing_address', text(d.billing_address));
	put('invoice_currency', d.invoice_currency || null);
	return out;
}

/** What changed between two drafts, as API field names. Used to send only the edits. */
export function changedKeys(before: Draft, after: Draft): string[] {
	const keys: string[] = [];
	const a = toPayload(before);
	const b = toPayload(after);
	for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) keys.push(k);
	return keys;
}

export const LOCKED_AFTER_QUOTE = new Set(['product_name', 'category', 'hs_code', 'quantity', 'unit', 'target_price', 'target_currency', 'target_visible', 'sample_pref', 'incoterm', 'payment_terms', 'dest_country', 'dest_port', 'packaging', 'visibility', 'required_certs', 'supplier_country', 'min_supplier_years', 'billing_name', 'tax_no', 'billing_address', 'invoice_currency']);
export const ATTACH_TYPES = ['application/pdf', 'image/jpeg', 'image/png', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'];
export const ATTACH_MAX = 20_000_000;
