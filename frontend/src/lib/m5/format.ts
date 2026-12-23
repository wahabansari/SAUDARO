/** Words for Module 5. The server decides every status, number and amount; this file only names them. */
import type { Tone } from '$lib/orders/format';

export const DOC_NAMES: Record<string, string> = { proforma: 'Proforma invoice', commercial: 'Commercial invoice', credit_note: 'Credit note' };
export const DOC_SHORT: Record<string, string> = { proforma: 'Proforma', commercial: 'Invoice', credit_note: 'Credit note' };
export const STATUS: Record<string, [string, Tone]> = {
	draft: ['Draft', ''], sent: ['Sent', 'b'], viewed: ['Viewed', 'b'], accepted: ['Accepted', 'n'], paid: ['Paid', 'n'],
	overdue: ['Overdue', 'w'], expired: ['Expired', ''], void: ['Void', '']
};
export const INCOTERMS = ['EXW', 'FCA', 'CPT', 'CIP', 'DAP', 'DPU', 'DDP', 'FAS', 'FOB', 'CFR', 'CIF'];
export const UNITS = ['MT', 'kg', 'piece', 'carton', 'litre', 'set', 'pair', 'm', 'm2', 'm3'];
export const SWATCHES = ['#1F4C9E', '#0F766E', '#15803D', '#B45309', '#B91C1C', '#7C3AED', '#334155', '#0E7490'];
export const EVENTS: Record<string, string> = {
	created: 'Created', sent: 'Sent', resent: 'Sent again', viewed: 'Viewed by the client', accepted: 'Accepted',
	paid: 'Marked as paid', overdue: 'Became overdue', expired: 'Expired', reminded: 'Reminder sent', void: 'Voided', voided: 'Voided',
	credit_note: 'Credit note created', credited: 'Credit note created'
};
export const SOURCES: Record<string, string> = {
	whatsapp: 'WhatsApp', linkedin: 'LinkedIn', email: 'Email', facebook: 'Facebook', qr: 'QR code', widget: 'Quote button', direct: 'Direct', other: 'Other'
};
export const INVITE_STATUS: Record<string, [string, Tone]> = {
	invited: ['Invited', ''], joined: ['Joined', 'b'], verified: ['Verified', 'n'], first_deal: ['First deal done', 'n'],
	cancelled: ['Cancelled', ''], expired: ['Expired', '']
};
export const CLAIM_STATUS: Record<string, [string, Tone]> = {
	submitted: ['Submitted', ''], in_review: ['In review', 'b'], confirmed: ['Checked by Saudaro', 'n'], rejected: ['Not accepted', 'bad']
};
export const REWARDS: Record<string, string> = {
	pro_month: '1 month of Pro', pro_6_months: '6 months of Pro', featured_week: 'A featured week', business_year: '12 months of Business', partner_badge: 'Partner badge'
};
export const USAGE_LABEL: Record<string, string> = { invoices: 'Invoices this month', quotes: 'Quotations this month', listings: 'Product listings', team_seats: 'Team seats' };

/** Messages for the Module 5 error codes (section 9 of the design doc). */
export const M5_MESSAGES: Record<string, string> = {
	INVOICE_LOCKED: 'This invoice was already sent and cannot be changed.',
	VERSION_CONFLICT: 'This draft changed in another tab or by a teammate. Reload to see the newest copy.',
	ORDER_NOT_INVOICEABLE: 'This order cannot be invoiced.',
	CURRENCY_MISMATCH: 'The currency must match the order.',
	TOTAL_DIFFERS_FROM_ORDER: 'The total differs from the order. Give a reason and confirm it.',
	ITEM_NOT_IN_ORDER: 'An item is not in the order. Ask an admin.',
	RECIPIENT_NOT_ALLOWED: 'This address cannot be used.',
	PLAN_LIMIT: 'Your plan limit is reached.',
	PLAN_FEATURE: 'This is not part of your plan.',
	LISTING_LIMIT: 'Your plan listing limit is reached.',
	SEAT_LIMIT: 'Your plan has no free team seat.',
	PAID_VIA_ORDER: 'Payment follows the order. Confirm it on the Payments page.',
	INVOICE_PAID: 'A paid invoice cannot be voided. Create a credit note.',
	CREDIT_TOO_HIGH: 'The credit is higher than what is left on the invoice.',
	CREDIT_BAD_PARENT: 'A credit note needs a sent commercial invoice.',
	RESEND_LIMIT: 'You can resend an invoice 3 times a day.',
	PDF_FAILED: 'We could not make the PDF. Nothing was sent. Try again.',
	ASSET_INVALID: 'Use a PNG or JPEG up to 1 MB.',
	IMPORT_FILE_INVALID: 'We could not read this file. Choose another file.',
	IMPORT_HEADER_INVALID: 'The first row must match the template. Download the template again.',
	IMPORT_TOO_MANY_ROWS: 'Up to 500 rows at a time. Split the file.',
	IMPORT_NOT_READY: 'This upload is not ready yet.',
	ROW_NOT_OK: 'Fix or skip the rows with problems first.',
	INVITE_RATE: 'You reached today’s limit of 20 invitations. Try tomorrow.',
	PLAN_REQUEST_EXISTS: 'You already have an open plan request.',
	STORE_NOT_LIVE: 'Share tools open after your store is published and verified.',
	CLAIM_BAD_STATE: 'This claim is under review.',
	EXPORT_RANGE: 'Choose a period of up to one year.'
};
/** Codes that open the plan limit dialog. */
export const PLAN_CODES = new Set(['PLAN_LIMIT', 'PLAN_FEATURE', 'LISTING_LIMIT', 'SEAT_LIMIT']);

/** The decimals a money input may have: 4 for quantity and unit price. */
export function cleanDecimal(raw: string, places = 4): string {
	const s = raw.trim().replace(/\s/g, '').replace(',', '.');
	if (!/^\d+(\.\d+)?$/.test(s)) return '';
	const [i, d = ''] = s.split('.');
	return d ? `${i}.${d.slice(0, places)}` : i;
}
/** A plain calendar date (YYYY-MM-DD) as text, never shifted by a time zone. */
export function plainDate(d: string | null | undefined): string {
	if (!d) return '';
	const [y, m, day] = d.slice(0, 10).split('-').map(Number);
	return new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, day)));
}
/** Splits pasted text into e-mail candidates. */
export function parseEmails(raw: string): { good: string[]; bad: string[] } {
	const parts = raw.split(/[\s,;]+/).map((p) => p.trim().toLowerCase()).filter(Boolean);
	const good: string[] = [];
	const bad: string[] = [];
	for (const p of new Set(parts)) (/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(p) ? good : bad).push(p);
	return { good, bad };
}

export const LIMIT_LABEL: Record<string, string> = { listings: 'product listings', quotes_month: 'quotations a month', invoices_month: 'invoices a month', team_seats: 'team seats' };
export const FEATURE_LABEL: Record<string, string> = {
	templates: 'All invoice templates', logo: 'Your logo on invoices', accent: 'Accent colour', signature: 'Signature', stamp: 'Company stamp',
	footer: 'Custom footer', powered_by: 'Remove “made with Saudaro” line', exports: 'CSV exports', support: 'Priority support'
};
export const REQUEST_STATUS: Record<string, string> = { pending: 'Waiting for us', awaiting_payment: 'Waiting for your payment', approved: 'Approved', rejected: 'Declined', withdrawn: 'Withdrawn' };
export const IMPORT_STATUS: Record<string, [string, Tone]> = {
	queued: ['Waiting', 'n'], parsing: ['Reading', 'n'], ready: ['Ready to add', 'b'], failed: ['Failed', 'bad'], published: ['Added', 'n'], expired: ['Expired', 'n']
};
export const IMPORT_COLUMNS: Array<[string, string]> = [['name', 'Name'], ['category', 'Category'], ['hs_code', 'HS code'], ['price', 'Price'], ['unit', 'Unit'], ['moq', 'MOQ'], ['incoterm', 'Incoterm']];
