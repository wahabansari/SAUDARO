/** Shapes of the Module 5 API answers. Amounts are strings; the browser never adds or compares them. */
export type DocType = 'proforma' | 'commercial' | 'credit_note';
export type Side = 'issuer' | 'client';

export interface InvoiceRow {
	id: string; doc_type: DocType; number: string | null; status: string; currency: string; issue_date: string | null;
	valid_until: string | null; due_date: string | null; total: string; order_id: string | null; client_company_id: string | null;
	bill_to_name: string | null; parent_invoice_id: string | null; sent_at: string | null; paid_at: string | null;
	version: number; side: Side; allowed_actions: string[]; created_at: string;
}
export interface InvoiceItem { position?: number; description: string; hs_code: string | null; quantity: string; unit: string; unit_price: string; amount?: string }
export interface InvoiceFull extends InvoiceRow {
	incoterm: string | null; incoterm_place: string | null; payment_terms_code: string | null; port_of_loading: string | null;
	lead_time_days: number | null; bill_to_address: string | null; bill_to_tax_no: string | null; freight: string | null;
	insurance: string | null; discount: string | null; subtotal: string | null; total_words: string | null; terms_text: string | null;
	message_text: string | null; template: 'classic' | 'modern' | 'minimal'; accent_color: string | null; show_qr: boolean;
	show_signature: boolean; signatory_name: string | null; credit_reason: string | null; total_differs_reason: string | null;
	remind_before_days: number | null; first_viewed_at: string | null; accepted_at: string | null; paid_note: string | null;
	void_reason: string | null; void_at: string | null; has_pdf: boolean; pdf_sha256: string | null;
	freight_allowed: boolean; insurance_allowed: boolean; items: InvoiceItem[];
}
export interface InvoicePage { items: InvoiceRow[]; next_cursor: string | null }
export interface Summary {
	currencies: Array<{ currency: string; outstanding: string; overdue: string; paid_this_month: string }>;
	counts: Record<string, number>;
}
export interface InvoiceEvent { kind: string; at: string; meta: Record<string, unknown> }
export interface EligibleOrder {
	id: string; number: string; product_title: string; currency: string; total: string; buyer: string;
	has_proforma: boolean; has_commercial: boolean;
}
export interface Calc {
	amounts: string[]; subtotal: string; freight: string; insurance: string; discount: string; total: string;
	total_words: string; freight_allowed: boolean; insurance_allowed: boolean;
}
export interface PlanT {
	code: string; name: string; price_usd_month: string; limits: Record<string, number | null>;
	features: Record<string, unknown>; search_boost: number;
}
export interface Quota { limit: number | null; used: number }
export interface MyPlan {
	plan: { code: string; name: string; limits: Record<string, number | null>; features: Record<string, unknown>; source: string | null; ends_at: string | null; grace_until: string | null };
	usage: { quotes: Quota; invoices: Quota; listings: Quota; seats: Quota; resets_on: string | null };
	grants: Array<Record<string, unknown>>;
	request: { id: string; plan_code: string; status: string; contact_note: string | null; staff_note: string | null; created_at: string } | null;
}
export interface ImportJob {
	id: string; status: string; original_name: string; total_rows: number; ok_rows: number; error_rows: number;
	published_rows: number; fail_reason: string | null; expires_at: string | null; created_at: string;
}
export interface ImportRow {
	row_no: number; status: string; values: Record<string, string | null> | null; raw: Record<string, string>;
	errors: Record<string, string> | null; product_id: string | null;
}
export interface ShareData {
	share_title: string | null; share_text: string | null; button_text: string; button_color: 'brand' | 'dark' | 'light';
	store_name: string; slug: string;
	links: { url: string; whatsapp: string; linkedin: string; email: string; facebook: string; qr_url: string };
}
export interface ShareStats { days: number; total: number; by_day: Array<{ day: string; views: number }>; by_source: Array<{ source: string; views: number }> }
export interface ReferralData {
	code: string; link: string; counted: number; by_status: Record<string, number>; next_milestone: number | null;
	milestones: Array<{ at: number; reached: boolean; rewards: string[] }>;
	rewards: Array<{ milestone: number; type: string; status: string; earned_at: string }>;
}
export interface InvitationRow {
	id: string; channel: string; email: string | null; status: string; counted: boolean; sent_at: string | null;
	joined_at: string | null; verified_at: string | null; reminders: number; created_at: string;
}
export interface ClaimRow {
	id: string; counterparty_name: string; counterparty_country: string; counterparty_email: string | null;
	goods_summary: string; year: number; status: string; counterparty_answer: string | null; reject_reason: string | null; created_at: string;
}
