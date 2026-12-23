import { COUNTRIES } from '$lib/countries';

const names = new Map<string, string>(COUNTRIES.map((c) => [c.code, c.name]));
export const countryName = (code: string | null | undefined): string =>
	code ? (names.get(code) ?? new Intl.DisplayNames(['en'], { type: 'region' }).of(code) ?? code) : '';

const num = (v: string | number): string => {
	const n = Number(v);
	return Number.isInteger(n) ? n.toLocaleString('en-US') : n.toLocaleString('en-US', { maximumFractionDigits: 2 });
};
export const qty = (v: string | number): string => num(v);

export function priceRange(p: { currency: string; min: string | null; max: string | null; on_request: boolean }): string {
	if (p.on_request || (p.min === null && p.max === null)) return 'Price on request';
	const lo = num(p.min ?? p.max!);
	const hi = num(p.max ?? p.min!);
	return lo === hi ? `${p.currency} ${lo}` : `${p.currency} ${lo}–${hi}`;
}

export function leadTime(days: number[] | null | undefined): string | null {
	if (!days?.length) return null;
	return days.length > 1 && days[0] !== days[1] ? `${days[0]}–${days[1]} days` : `${days[days.length - 1]} days`;
}

export const LEVEL_NAMES: Record<number, string> = { 0: 'Not verified', 1: 'Registered', 2: 'Verified', 3: 'Verified+' };

export function percent(v: string | null | undefined): string | null {
	if (v === null || v === undefined) return null;
	const n = Number(v);
	return Number.isFinite(n) ? `${Math.round(n <= 1 ? n * 100 : n)}%` : null;
}

export const initials = (name: string): string =>
	name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('');

export const KIND_LABELS: Record<string, string> = {
	registration: 'Company registration', tax: 'Tax registration', bank_letter: 'Bank letter', certificate: 'Certificate',
	export_licence: 'Export licence', factory_audit: 'Factory audit', supplier_contract: 'Supplier contract',
	warehouse_proof: 'Warehouse proof', coa: 'Certificate of analysis', spec_sheet: 'Specification sheet',
	catalogue: 'Catalogue', msds: 'Safety data sheet', test_report: 'Test report', datasheet: 'Datasheet'
};
export const kindLabel = (k: string): string => KIND_LABELS[k] ?? k.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

/** Only paths on this site are allowed as a return address (blocks open redirects). */
export const safeReturn = (value: string | null | undefined): string =>
	value && /^\/(?![/\\])/.test(value) ? value : '/';
