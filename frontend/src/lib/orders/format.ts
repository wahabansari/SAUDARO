/** Words and formats for Module 4. The server decides every status and amount; this file only names them. */
import type { ActivityT } from './types';

export type Tone = '' | 'n' | 'w' | 'b' | 'bad' | 'd';
const zeroDecimals = new Set(['JPY']);
const cache = new Map<string, Intl.NumberFormat>();

/** Formats an amount string for display. It never adds, multiplies or compares amounts. */
export function formatMoney(amount: string | null | undefined, currency: string): string {
	if (amount === null || amount === undefined || amount === '') return '';
	let f = cache.get(currency);
	if (!f) {
		const d = zeroDecimals.has(currency) ? 0 : 2;
		try {
			f = new Intl.NumberFormat('en-US', { style: 'currency', currency, currencyDisplay: 'code', minimumFractionDigits: d, maximumFractionDigits: d });
		} catch {
			f = new Intl.NumberFormat('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
		}
		cache.set(currency, f);
	}
	const n = Number(amount);
	return Number.isFinite(n) ? f.format(n).replace(/\u00a0/g, ' ') : amount;
}
export const decimalsOf = (currency: string): number => (zeroDecimals.has(currency) ? 0 : 2);
/** A typed amount: a comma or a point, the decimals of the currency, sent as a string. */
export function cleanAmount(raw: string, currency: string): string {
	const s = raw.trim().replace(/\s/g, '').replace(',', '.');
	if (!/^\d+(\.\d+)?$/.test(s)) return '';
	const [i, d = ''] = s.split('.');
	const n = decimalsOf(currency);
	return n === 0 ? i : `${i}.${d.padEnd(n, '0').slice(0, n)}`;
}

const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const dayYear = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
const stamp = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
export const shortDate = (iso: string | null | undefined): string => (iso ? day.format(new Date(iso)) : '');
export const longDate = (iso: string | null | undefined): string => (iso ? dayYear.format(new Date(iso)) : '');
export const dateTime = (iso: string | null | undefined): string => (iso ? stamp.format(new Date(iso)) : '');

/** "Due in 2 days", measured on the server clock. */
export function dueText(iso: string | null, now: number): { text: string; tone: '' | 'w' | 'bad' } {
	if (!iso) return { text: '', tone: '' };
	const days = Math.ceil((new Date(iso).getTime() - now) / 86_400_000);
	if (days < 0) return { text: `Overdue since ${shortDate(iso)}`, tone: 'bad' };
	if (days === 0) return { text: 'Due today', tone: 'w' };
	return { text: days === 1 ? 'Due tomorrow' : `Due ${shortDate(iso)}, ${days} days left`, tone: days < 3 ? 'w' : '' };
}

export const ORDER_STATUS: Record<string, [string, Tone]> = {
	confirmed: ['Confirmed', 'b'], in_production: ['In production', 'b'], shipped: ['Shipped', 'b'],
	delivered: ['Delivered', 'n'], completed: ['Completed', 'n'], cancelled: ['Cancelled', 'bad']
};
export const STEP_STATUS: Record<string, [string, Tone]> = {
	locked: ['Not started', ''], due: ['Your turn', 'w'], proof_sent: ['Proof sent', 'b'], partial: ['Partial', 'w'],
	lc_opened: ['L/C opened', 'b'], confirmed: ['Confirmed', 'n'], on_hold: ['On hold', 'bad'], cancelled: ['Cancelled', '']
};
export const DOC_STATUS: Record<string, [string, Tone]> = {
	done: ['Done', 'n'], draft: ['Draft', 'b'], due_soon: ['Due soon', 'w'], needed: ['Needed', 'w'], waiting: ['Waiting', ''], skipped: ['Not needed', '']
};
export const DISPUTE_STATUS: Record<string, [string, Tone]> = {
	draft: ['Draft', ''], open: ['Open', 'w'], responded: ['Replied', 'b'], under_review: ['Under review', 'b'],
	proposed: ['Proposal made', 'w'], resolved: ['Resolved', 'n'], withdrawn: ['Withdrawn', '']
};
export const REFUND_STATUS: Record<string, [string, Tone]> = {
	owed: ['Owed', 'w'], sent: ['Sent', 'b'], confirmed: ['Confirmed', 'n'], disputed: ['Not arrived', 'bad']
};
export const PROOF_STATUS: Record<string, string> = {
	pending: 'Waiting for the seller', received: 'Money received', different_amount: 'Different amount received',
	not_received: 'Not received', withdrawn: 'Withdrawn'
};
export const MILESTONES: Record<string, string> = {
	confirmed: 'Confirmed', payment_gate: 'Payment', production: 'Production', inspection: 'Inspection', shipped: 'Shipped', delivered: 'Delivered'
};
export const TERMS: Record<string, string> = {
	TT_100_ADVANCE: 'T/T 100% advance', TT_50_50: 'T/T 50% advance, 50% against documents', TT_30_70: 'T/T 30% advance, 70% against documents',
	TT_30_40_30: 'T/T 30% advance, 40% after inspection, 30% against documents', TT_AFTER_DELIVERY: 'T/T after delivery',
	LC_AT_SIGHT: 'L/C at sight', OTHER: 'Other terms'
};
export const UNLOCK: Record<string, string> = {
	on_order: 'Opens when the order is confirmed', after_inspection: 'Opens when the inspection passes',
	against_documents: 'Opens when the final bill of lading is uploaded', on_delivery: 'Opens when the goods are delivered', lc: 'Opens with the letter of credit'
};
export const DOC_NAMES: Record<string, string> = {
	proforma_invoice: 'Proforma invoice', purchase_contract: 'Purchase contract', letter_of_credit: 'Letter of credit',
	pre_shipment_inspection: 'Pre-shipment inspection report', commercial_invoice: 'Commercial invoice', packing_list: 'Packing list',
	bill_of_lading: 'Bill of lading', certificate_of_origin: 'Certificate of origin', phytosanitary_certificate: 'Phytosanitary certificate',
	delivery_order: 'Delivery order', import_customs_declaration: 'Import customs declaration', halal_certificate: 'Halal certificate'
};
export const PHASES: Record<string, string> = { before_shipping: 'Before shipping', at_shipping: 'At shipping', at_arrival: 'At arrival' };
export const PROVIDERS: Record<string, string> = {
	seller: 'Seller', buyer: 'Buyer', both: 'Both sides', buyer_bank: 'Buyer’s bank', inspector: 'Inspector', shipping_line: 'Shipping line',
	chamber_of_commerce: 'Chamber of commerce', plant_protection: 'Plant protection office', buyer_agent: 'Clearing agent', certifier: 'Certifier'
};
export const DISPUTE_KINDS: Record<string, string> = {
	not_shipped: 'Goods not shipped', quality: 'Quality problem', late: 'Late delivery', payment: 'Payment problem',
	documents: 'Document problem', other: 'Something else'
};
export const BUYER_KINDS = ['not_shipped', 'quality', 'late', 'payment', 'documents', 'other'];
export const SELLER_KINDS = ['payment', 'other'];
export const OUTCOMES: Record<string, string> = {
	replacement: 'Replacement goods', partial_refund: 'Partial refund', full_refund: 'Full refund', more_time: 'More time'
};
export const SELLER_OUTCOMES = ['more_time', 'partial_refund'];
export const CANCEL_REASONS: Record<string, string> = {
	seller_cannot_ship: 'The seller cannot ship', cannot_pay: 'The buyer cannot pay', terms_changed: 'The terms changed', other: 'Another reason'
};
export const RULES: Record<string, string> = {
	name_mismatch: 'A name differs from the order', hs_mismatch: 'The HS code differs', quantity_mismatch: 'The quantity differs', date_order: 'The dates are out of order'
};
export const DOC_ISSUE_TEXT: Record<string, string> = {
	name_mismatch: 'A name on this document does not match the order or another document.',
	hs_mismatch: 'The HS code on this document is different from the order.',
	quantity_mismatch: 'The quantity on this document is different from the order.',
	date_order: 'The dates on the documents are not in a sensible order.'
};
export const TASK_TEXT: Record<string, string> = {
	'task.upload.purchase_contract': 'Review the purchase contract', 'task.upload.proforma_invoice': 'Review the proforma invoice',
	'task.book_inspection': 'Book the inspection', 'task.confirm_payment': 'Confirm the payment', 'task.confirm_refund': 'Confirm the refund arrived',
	'task.confirm_shipping': 'Confirm the shipping instructions', 'task.decide_proposal': 'Answer the staff proposal', 'task.pay_step': 'Pay the next step',
	'task.respond_dispute': 'Reply to the problem report', 'task.review_packing_list': 'Review the packing list', 'task.send_refund': 'Send the refund and record it'
};
export function taskText(key: string): string {
	if (TASK_TEXT[key]) return TASK_TEXT[key];
	if (key.startsWith('task.upload.')) return `Upload the ${(DOC_NAMES[key.slice(12)] ?? key.slice(12).replace(/_/g, ' ')).toLowerCase()}`;
	return key.replace(/^task\./, '').replace(/[._]/g, ' ');
}
const SIDE = (s: string | null): string => (s === 'buyer' ? 'Buyer' : s === 'seller' ? 'Seller' : s === 'staff' ? 'Saudaro staff' : 'System');
export function activityText(e: ActivityT): string {
	const d = e.data as Record<string, unknown>;
	const doc = typeof d.code === 'string' ? (DOC_NAMES[d.code] ?? d.code) : 'A document';
	const map: Record<string, string> = {
		'order.created': 'Order created', 'order.payment_gate': 'Payment step opened', 'order.shipment': 'Shipment details saved',
		'order.inspection': 'Inspection updated', 'order.shipping_instructions': 'Shipping instructions confirmed', 'order.shipped': 'Marked as shipped',
		'order.delivered': 'Marked as delivered', 'order.completed': 'Order completed', 'order.cancelled': 'Order cancelled',
		'payment.details_shared': 'Payment details shared', 'payment.details_ack': 'Changed details confirmed by phone',
		'payment.proof_sent': 'Payment proof sent', 'payment.proof_withdrawn': 'Payment proof withdrawn', 'payment.confirmed': 'Payment confirmed',
		'document.uploaded': `${doc} uploaded`, 'document.accepted': `${doc} accepted`,
		'dispute.opened': 'A problem was reported', 'dispute.replied': 'The other side replied', 'review.published': 'Review published',
		'refund.owed': 'Refund owed', 'refund.sent': 'Refund sent', 'refund.confirmed': 'Refund confirmed', 'refund.disputed': 'Refund did not arrive'
	};
	return map[e.kind] ?? e.kind.replace(/[._]/g, ' ');
}
export const actorText = (e: ActivityT): string => SIDE(e.actor_side);
export const eventText = (kind: string): string =>
	({
		opened: 'Problem reported', evidence_added: 'Evidence added', evidence_requested: 'Staff asked for more evidence', store_replied: 'The other side replied',
		review_started: 'Staff started a review', requested: 'A review was requested', proposal_made: 'Staff made a proposal',
		proposal_accepted: 'A side accepted the proposal', proposal_rejected: 'A side rejected the proposal', resolved: 'Resolved', withdrawn: 'Withdrawn',
		deadline_missed: 'The reply deadline passed', closed: 'Closed by staff', agreed: 'Both sides agreed'
	})[kind] ?? kind.replace(/_/g, ' ');
export const REVIEW_REASON: Record<string, string> = {
	not_completed: 'The order is not completed yet.', related_party: 'This order cannot be reviewed because both companies are linked.',
	only_buyer: 'Only the buyer can review an order.', dispute_open: 'A problem is still open.', unpaid: 'This opens after the last payment is confirmed.',
	window_closed: 'The review time ended.', exists: 'You already reviewed this order.'
};
