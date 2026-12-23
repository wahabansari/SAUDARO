/** The catalog's filters live in the URL. This file turns the URL into a clean object and back. Unknown values are dropped. */
export const INCOTERM_GROUPS: Array<{ label: string; codes: string[] }> = [
	{ label: 'FOB', codes: ['FOB'] },
	{ label: 'CFR / CIF', codes: ['CFR', 'CIF'] },
	{ label: 'FCA', codes: ['FCA'] },
	{ label: 'EXW', codes: ['EXW'] },
	{ label: 'DAP / DDP', codes: ['DAP', 'DDP'] }
];
export const CERTS: Array<{ code: string; label: string }> = [
	{ code: 'halal', label: 'Halal' }, { code: 'haccp', label: 'HACCP' }, { code: 'iso22000', label: 'ISO 22000' },
	{ code: 'globalgap', label: 'GlobalG.A.P.' }, { code: 'organic', label: 'Organic' }, { code: 'brcgs', label: 'BRCGS' }, { code: 'ce', label: 'CE' }
];
export const SORTS: Array<[string, string]> = [
	['relevant', 'Most relevant'], ['newest', 'Newest'], ['price_asc', 'Price, low to high'],
	['price_desc', 'Price, high to low'], ['moq_asc', 'Minimum order, low to high'], ['verified', 'Verified first']
];
const CURRENCIES = ['USD', 'EUR', 'GBP', 'AED', 'PKR', 'INR', 'CNY', 'JPY'];
const INCOTERMS = ['EXW', 'FCA', 'CPT', 'CIP', 'DAP', 'DPU', 'DDP', 'FAS', 'FOB', 'CFR', 'CIF'];

export interface Filters {
	q: string; origin: string[]; incoterm: string[]; cert: string[];
	price_min: string; price_max: string; currency: string;
	moq_min: string; moq_max: string; moq_unit: string;
	verified: boolean; samples: boolean; negotiable: boolean; lc: boolean;
	lead_days_max: string; sort: string; level: string;
}
export const EMPTY: Filters = {
	q: '', origin: [], incoterm: [], cert: [], price_min: '', price_max: '', currency: '', moq_min: '', moq_max: '', moq_unit: '',
	verified: false, samples: false, negotiable: false, lc: false, lead_days_max: '', sort: '', level: ''
};

const csv = (v: string | null, ok: (x: string) => boolean, max: number): string[] =>
	(v ?? '').split(',').map((x) => x.trim()).filter(ok).slice(0, max);
/** Accepts "1 200", "1,200.50" or "$1200" and returns digits with an optional decimal part, or ''. */
export function cleanNumber(raw: string | null | undefined): string {
	const t = (raw ?? '').replace(/[^\d.]/g, '');
	return /^\d+(\.\d{1,2})?$/.test(t) && Number(t) < 1e12 ? t : '';
}

export function filtersFromUrl(url: URL): Filters {
	const g = (k: string) => url.searchParams.get(k);
	const q = (g('q') ?? '').trim().slice(0, 80);
	const pmin = cleanNumber(g('price_min'));
	const pmax = cleanNumber(g('price_max'));
	const mmin = cleanNumber(g('moq_min'));
	const mmax = cleanNumber(g('moq_max'));
	const swap = pmin && pmax && Number(pmin) > Number(pmax);
	const swapM = mmin && mmax && Number(mmin) > Number(mmax);
	const cur = (g('currency') ?? '').toUpperCase();
	const lead = Number(g('lead_days_max'));
	const sort = g('sort') ?? '';
	return {
		q: q.length >= 2 ? q : '',
		origin: csv(g('origin'), (x) => /^[A-Z]{2}$/.test(x), 5),
		incoterm: csv(g('incoterm'), (x) => INCOTERMS.includes(x), 11),
		cert: csv(g('cert'), (x) => CERTS.some((c) => c.code === x), 6),
		price_min: swap ? pmax : pmin,
		price_max: swap ? pmin : pmax,
		currency: CURRENCIES.includes(cur) ? cur : '',
		moq_min: swapM ? mmax : mmin,
		moq_max: swapM ? mmin : mmax,
		moq_unit: /^[a-zA-Z ]{1,20}$/.test(g('moq_unit') ?? '') ? g('moq_unit')! : '',
		verified: g('verified') === '1',
		samples: g('samples') === '1',
		negotiable: g('negotiable') === '1',
		lc: g('lc') === '1',
		lead_days_max: [15, 30, 45].includes(lead) ? String(lead) : '',
		sort: SORTS.some(([k]) => k === sort) && (sort !== 'relevant' || q.length >= 2) ? sort : '',
		level: ['1', '2', '3'].includes(g('level') ?? '') ? g('level')! : ''
	};
}

/** The query string for the browser address bar (lists as comma separated values). */
export function filtersToUrlParams(f: Filters): URLSearchParams {
	const p = new URLSearchParams();
	const put = (k: string, v: string) => v && p.set(k, v);
	put('q', f.q);
	put('origin', f.origin.join(','));
	put('incoterm', f.incoterm.join(','));
	put('cert', f.cert.join(','));
	put('price_min', f.price_min); put('price_max', f.price_max); put('currency', f.currency);
	put('moq_min', f.moq_min); put('moq_max', f.moq_max); put('moq_unit', f.moq_unit);
	if (f.verified) p.set('verified', '1');
	if (f.samples) p.set('samples', '1');
	if (f.negotiable) p.set('negotiable', '1');
	if (f.lc) p.set('lc', '1');
	put('lead_days_max', f.lead_days_max); put('sort', f.sort); put('level', f.level);
	return p;
}

/** The query for the API (lists as repeated keys). */
export function filtersToApiParams(f: Filters, extra: Record<string, string> = {}): URLSearchParams {
	const p = new URLSearchParams();
	for (const [k, v] of Object.entries(f)) {
		if (Array.isArray(v)) v.forEach((x) => p.append(k, x));
		else if (typeof v === 'boolean') v && p.set(k, 'true');
		else if (v) p.set(k, v);
	}
	if (p.has('moq_min') || p.has('moq_max')) if (!p.has('moq_unit')) { p.delete('moq_min'); p.delete('moq_max'); }
	for (const [k, v] of Object.entries(extra)) p.set(k, v);
	return p;
}

export function activeCount(f: Filters): number {
	let n = f.origin.length + f.incoterm.length + f.cert.length;
	for (const k of ['price_min', 'price_max', 'moq_min', 'moq_max', 'lead_days_max', 'level'] as const) if (f[k]) n++;
	for (const k of ['verified', 'samples', 'negotiable', 'lc'] as const) if (f[k]) n++;
	return n;
}
/** Total across the whole result set. Every product has exactly one verification level, so the level facet adds up to it. */
export const totalFromFacets = (facets: { level: Array<{ count: number }> } | null): number | null =>
	facets ? facets.level.reduce((a, b) => a + b.count, 0) : null;
