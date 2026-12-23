export interface CompanyMini { id: string; name: string; slug: string | null; city: string | null; country: string | null; level: number }
export interface OfferT {
	id: string; thread_id: string; from_me: boolean; status: 'pending' | 'accepted' | 'countered' | 'expired' | 'withdrawn';
	price: string; currency: string; qty: string; unit: string; incoterm: string; port: string | null;
	payment_terms: string | null; lead_time_days: number | null; valid_until: string; note: string | null;
	total: string; parent_offer_id: string | null; created_at: string; offer_hash: string;
}
export interface FileT { id: string; name: string | null; mime: string; size_bytes: number }
export interface SampleBrief { id: string; status: string; type: string; qty: string; unit: string; product_title: string | null }
export interface MessageT {
	id: number; ref: string; type: 'text' | 'offer' | 'file' | 'system' | 'sample'; body: string | null;
	masked: boolean; removed: boolean; from_me: boolean | null; created_at: string;
	offer: OfferT | null; file: FileT | null; sample: SampleBrief | null; client_id: string | null; masked_warning: boolean;
	/** Set on the client only, for a message that is still being sent or failed. */
	pending?: boolean; failed?: boolean;
}
export interface MessagePage { items: MessageT[]; has_more: boolean; other_last_read_id: number }
export interface ThreadT {
	id: string; kind: string; status: string; rfq_id: string | null; rfq_number: string | null; subject: string | null;
	other: CompanyMini; i_am: 'buyer' | 'seller';
	last_message: { preview: string | null; type: string; at: string; from_me: boolean | null } | null;
	unread: number; muted: boolean;
	pending_offer: { id: string; from_me: boolean; price: string; currency: string; qty: string; unit: string; valid_until: string } | null;
	deal_id: string | null; blocked_by_me: boolean; blocked_me: boolean;
}
export interface ThreadPage { items: ThreadT[]; next_cursor: string | null; counts: Record<string, number> }
export interface DealT {
	id: string; thread_id: string; rfq_id: string | null; product_title: string | null; qty: string; unit: string; price: string;
	currency: string; incoterm: string; port: string | null; payment_terms: string | null; lead_time_days: number | null;
	total: string; agreed_at: string; status: string; buyer: CompanyMini; seller: CompanyMini;
}
export interface ThreadDetail extends ThreadT {
	other_online: boolean; other_last_read_id: number; deal: DealT | null; price_history: OfferT[]; files: FileT[];
	rfq_product: string | null; rfq_quantity: string | null; rfq_unit: string | null;
}
export interface NegotiationRow {
	thread_id: string; other: CompanyMini; subject: string | null; rfq_number: string | null; status: string; awaiting_you: boolean;
	last_price: string | null; currency: string | null; qty: string | null; unit: string | null; valid_until: string | null; updated_at: string | null;
}
export interface Negotiations {
	active: number; awaiting_you: number; deals: number;
	best: Array<{ subject: string; price: string; currency: string; unit: string; other_name: string; thread_id: string }>;
	items: NegotiationRow[];
}
export interface SampleT {
	id: string; thread_id: string; product_id: string | null; product_title: string | null; other: CompanyMini; i_am: 'buyer' | 'seller';
	type: string; qty: string; unit: string; test_purpose: string | null; courier_mode: string; fee_amount: string | null; fee_currency: string | null;
	note: string | null; status: string; decline_reason: string | null; courier: string | null; tracking_no: string | null;
	shipped_at: string | null; delivered_at: string | null; created_at: string;
	delivery: { company: string | null; contact: string | null; phone: string | null; address: string | null; city: string | null; country: string | null } | null;
}
export interface SamplePage { items: SampleT[]; next_cursor: string | null }
export interface NotificationT { id: string; kind: string; title: string; body_short: string | null; link: string | null; read: boolean; created_at: string }
export interface NotificationPage { items: NotificationT[]; unread: number; next_cursor: string | null }
export interface UnreadT { notifications: number; threads: number; rfqs_awaiting: number }
