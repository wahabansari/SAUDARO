/** Shapes returned by the Module 3 API (RFQs, board and quotations). Money and quantities are strings. */
export interface Named { slug: string; name: string }
export interface Attachment { id: string; name: string | null; mime: string; size_bytes: number }
export interface RfqEvent { kind: string; detail: Record<string, unknown>; created_at: string }

export interface Rfq {
	id: string; number: string | null; status: string; product_name: string | null; category: Named | null;
	hs_code: string | null; specs: string | null; quantity: string | null; unit: string | null;
	target_price: string | null; target_currency: string | null; target_visible: boolean;
	quotes_due_at: string | null; delivery_by: string | null; sample_pref: string; incoterm: string | null;
	payment_terms: string | null; dest_country: string | null; dest_port: string | null; packaging: string[];
	visibility: string; required_certs: string[]; supplier_country: string | null; min_supplier_years: number | null;
	billing_name: string | null; tax_no_set: boolean; billing_address: string | null; invoice_currency: string | null;
	invoice_prefs: Record<string, unknown>; published_at: string | null; closed_at: string | null;
	quote_count: number; attachments: Attachment[]; events: RfqEvent[]; private_link: string | null; created_at: string;
}
export interface RfqRow {
	id: string; number: string | null; status: string; product_name: string | null; quantity: string | null;
	unit: string | null; quotes_due_at: string | null; quote_count: number; awaiting_reply: number; created_at: string;
}
export interface RfqCounts { open: number; quotes_received: number; awaiting_reply: number; draft: number; closed: number }
export interface RfqPage { items: RfqRow[]; counts: RfqCounts; next_cursor: string | null }

export interface BoardItem {
	number: string; product_name: string; category: Named | null; quantity: string | null; unit: string | null;
	dest_country: string | null; dest_port: string | null; incoterm: string | null; quote_count: number;
	quotes_due_at: string | null; target_price: string | null; target_currency: string | null;
}
export interface BoardTotals { open_now: number; countries_asking: number; median_hours_to_first_quote: number | null }
export interface BoardPage { items: BoardItem[]; totals: BoardTotals; next_cursor: string | null }
export interface BoardDetail extends BoardItem {
	status: string; full: boolean; id: string | null; specs: string | null; hs_code: string | null;
	delivery_by: string | null; sample_pref: string | null; payment_terms: string | null; packaging: string[] | null;
	buyer_name: string | null; attachments: Attachment[] | null; my_quote_id: string | null; my_thread_id?: string | null;
}
export interface ForMeItem {
	id: string; number: string; product_name: string; quantity: string | null; unit: string | null;
	dest_country: string | null; quotes_due_at: string | null; quoted: boolean;
}

export interface StoreMini {
	slug: string; name: string; city: string | null; country: string; level: number;
	rating_avg: string | null; response_rate: string | null; on_time_rate: string | null;
}
export interface Quote {
	id: string; rfq_id: string; status: string; version: number; price: string; currency: string;
	qty_available: string; unit: string; incoterm: string; port: string | null; payment_terms: string | null;
	lead_time_days: number | null; moq: string | null; sample_policy: string; valid_until: string; note: string | null;
	has_file: boolean; created_at: string; updated_at: string; thread_id: string | null; tags: string[]; store: StoreMini | null;
}
export interface CompareRow { quote: Quote; certificates: string[] }
export interface Question {
	id: string; question: string; answer: string | null; is_public: boolean; store_name: string | null;
	created_at: string; answered_at: string | null;
}

/** The draft the wizard edits. Everything is text until it is sent, so a half-typed number is never lost. */
export interface Draft {
	product_name: string; category: string; hs_code: string; specs: string;
	quantity: string; unit: string; target_price: string; target_currency: string; target_visible: boolean;
	quotes_due: string; delivery_by: string; sample_pref: string;
	dest_country: string; dest_port: string; incoterm: string; payment_terms: string; packaging: string;
	visibility: string; required_certs: string[]; supplier_country: string; min_supplier_years: string;
	invite_slugs: string[];
	billing_name: string; tax_no: string; billing_address: string; invoice_currency: string;
}
