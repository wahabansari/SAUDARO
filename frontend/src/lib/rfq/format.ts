import { COUNTRIES } from '$lib/countries';

export const INCOTERMS = ['EXW', 'FCA', 'CPT', 'CIP', 'DAP', 'DPU', 'DDP', 'FAS', 'FOB', 'CFR', 'CIF'];
export const UNITS = ['MT', 'KG', 'Piece', 'Carton', 'Container', 'Litre', 'Pallet'];
export const CURRENCIES = ['USD', 'EUR', 'GBP', 'AED', 'PKR', 'INR', 'CNY', 'JPY'];
export const CERTS: Array<[string, string]> = [
	['halal', 'Halal'], ['haccp', 'HACCP'], ['iso22000', 'ISO 22000'], ['globalgap', 'GlobalG.A.P.'],
	['organic', 'Organic'], ['brcgs', 'BRCGS'], ['ce', 'CE']
];
export const PAYMENT_TERMS = [
	'L/C at sight', 'L/C at 30 days', 'L/C at 60 days', 'T/T 100% advance', 'T/T 50% advance, 50% before shipment',
	'T/T 30% advance, 70% against copy of documents', 'T/T after delivery', 'D/P (documents against payment)', 'D/A (documents against acceptance)',
	'Open account 30 days', 'Open account 60 days'
];
export const CUSTOM_PAYMENT = '__custom';
/** A few words per Incoterm, shown beside its name in the dropdown. */
export const INCOTERM_TAGS: Record<string, string> = {
	EXW: 'Buyer collects at seller\'s door', FCA: 'Seller hands over to your carrier', CPT: 'Seller pays freight to destination',
	CIP: 'Freight and insurance paid by seller', DAP: 'Seller delivers to your place', DPU: 'Delivered and unloaded',
	DDP: 'Seller delivers and pays duties', FAS: 'Seller delivers alongside the ship', FOB: 'Seller loads on your ship',
	CFR: 'Seller pays sea freight', CIF: 'Seller pays freight and insurance'
};
export const COUNTRY_LIST = COUNTRIES;

export const HINTS: Record<string, string> = {
	hs_code: 'The Harmonized System code is the 6 to 10 digit number customs uses to classify goods. If you do not know it, leave it empty. Stores can still quote.',
	EXW: 'Ex Works: the seller makes goods available at their premises. You arrange and pay for everything after that.',
	FCA: 'Free Carrier: the seller hands the goods to your carrier at a named place.',
	CPT: 'Carriage Paid To: the seller pays freight to the named place. Risk passes when goods are handed to the first carrier.',
	CIP: 'Carriage and Insurance Paid: like CPT, and the seller also buys insurance.',
	DAP: 'Delivered at Place: the seller delivers to your named place. You handle import clearance and duties.',
	DPU: 'Delivered at Place Unloaded: like DAP, and the seller also unloads.',
	DDP: 'Delivered Duty Paid: the seller delivers and pays import duties. The most work for the seller.',
	FAS: 'Free Alongside Ship: the seller delivers to the quay beside the ship at the port of loading.',
	FOB: 'Free On Board: the seller loads the goods on your ship at the port of loading. Common for sea freight.',
	CFR: 'Cost and Freight: the seller pays freight to your port. You pay for insurance.',
	CIF: 'Cost, Insurance and Freight: the seller pays freight and insurance to your port.',
	payment: 'Say how you want to pay, for example a letter of credit (L/C) or a bank transfer (T/T). Stores see this before they quote.'
};

const money = (v: string | number, max = 2): string => {
	const n = Number(v);
	return Number.isFinite(n) ? n.toLocaleString('en-US', { maximumFractionDigits: max }) : String(v);
};
/** Money of 0 or missing is "Not set", never "0". */
export const fmtMoney = (amount: string | null | undefined, currency?: string | null): string =>
	amount === null || amount === undefined || !Number(amount) ? 'Not set' : `${currency ?? ''} ${money(amount, 4)}`.trim();
export const fmtQty = (qty: string | null | undefined, unit?: string | null): string =>
	qty === null || qty === undefined ? 'Not set' : `${money(qty, 3)}${unit ? ` ${unit}` : ''}`;
export const countryOf = (code: string | null | undefined): string => COUNTRY_LIST.find((c) => c.code === code)?.name ?? code ?? '';

const dateFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
const dateTimeFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' });
export const fmtDate = (iso: string | null | undefined): string => (iso ? dateFmt.format(new Date(iso)) : '');
export const fmtDateTime = (iso: string | null | undefined): string => (iso ? dateTimeFmt.format(new Date(iso)) : '');

/** Words for the time left. Uses the server's clock offset, so a wrong clock on the computer does not show a wrong time. */
export function timeLeft(iso: string | null, now: number): { text: string; tone: 'ok' | 'warn' | 'bad' | 'gone' } {
	if (!iso) return { text: 'No deadline', tone: 'ok' };
	const ms = new Date(iso).getTime() - now;
	if (ms <= 0) return { text: 'Closed', tone: 'gone' };
	const mins = Math.floor(ms / 60000);
	const text = mins < 1 ? 'Less than a minute left' : mins < 60 ? `${mins} min left` : mins < 2880 ? `${Math.floor(mins / 60)} h left` : `${Math.floor(mins / 1440)} days left`;
	return { text, tone: mins < 10 ? 'bad' : mins < 60 ? 'warn' : 'ok' };
}

export const STATUS: Record<string, { label: string; tone: string }> = {
	open: { label: 'Open', tone: 'n' }, draft: { label: 'Draft', tone: '' }, closed: { label: 'Closed', tone: '' },
	expired: { label: 'Expired', tone: 'w' }, awarded: { label: 'Awarded', tone: 'b' }, cancelled: { label: 'Cancelled', tone: '' },
	sent: { label: 'Sent', tone: 'b' }, revised: { label: 'Revised', tone: 'b' }, withdrawn: { label: 'Withdrawn', tone: '' },
	accepted: { label: 'Accepted', tone: 'n' }
};
export const TAGS: Record<string, string> = { lowest_price: 'Best price', fastest: 'Fastest', top_rated: 'Top rated' };

export const EVENT_TEXT: Record<string, string> = {
	posted: 'RFQ posted', matched: 'Matching stores notified', quote_received: 'A store sent a quotation',
	quote_revised: 'A store revised its quotation', edited: 'RFQ updated', extended: 'Deadline extended',
	closed: 'RFQ closed', expired: 'RFQ expired', cancelled: 'RFQ cancelled'
};
