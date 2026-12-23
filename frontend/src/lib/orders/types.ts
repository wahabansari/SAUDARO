/** Shapes of the Module 4 API answers. Amounts are strings and are never added or compared in the browser. */
export type Side = 'buyer' | 'seller';
export type Role = 'owner' | 'admin' | 'sales' | 'viewer' | null;

export interface OrderRow {
	id: string; number: string; status: string; my_side: Side; product_title: string; quantity: string; unit: string;
	total: string; currency: string; counterparty: string; dispute_open: boolean; payment_on_hold: boolean;
	created_at: string; updated_at: string; needs_action: boolean;
}
export interface OrderPage { items: OrderRow[]; next_cursor: string | null; counts: Record<string, number> }
export interface OrderCore {
	id: string; number: string; status: string; dispute_open: boolean; payment_on_hold: boolean; product_title: string;
	quantity: string; unit: string; unit_price: string; currency: string; total: string; incoterm: string | null;
	load_port: string | null; discharge_port: string | null; payment_terms: string; payment_terms_text: string | null;
	payment_method: string; lead_time_days: number | null; ship_by: string | null; created_at: string;
	shipped_at: string | null; delivered_at: string | null; completed_at: string | null; cancelled_at: string | null;
	cancelled_by: Side | null; cancel_reason: string | null; thread_id: string | null; rfq_id: string | null; my_side: Side;
	counterparty: { store_name: string; slug: string | null; city: string | null; country: string | null };
}
export interface Milestone {
	code: string; status: string; position: number; due_at: string | null; done_at: string | null; progress: number | null;
	note: string | null; inspector?: string | null; date?: string | null; place?: string | null; result?: string | null;
}
export interface TaskT { id: string; kind: string; side: Side; title_key: string; ref_id: string | null; due_at: string | null; overdue: boolean; order_id?: string; order_number?: string }
export interface ShipmentT {
	booking_no: string | null; carrier: string | null; container_type: string | null; container_count: number | null;
	load_port_code: string | null; discharge_port_code: string | null; etd: string | null; eta: string | null;
	consignee_name: string | null; notify_party_name: string | null; shipping_instructions_confirmed_at: string | null;
	bl_number: string | null; tracking_url: string | null;
}
export interface ActivityT { id: number; kind: string; actor_side: Side | null; data: Record<string, unknown>; at: string }
export interface PaySummary { total: string; confirmed: string; currency: string; next_step_id: string | null; all_confirmed: boolean }
export interface OrderDetail {
	order: OrderCore; milestones: Milestone[]; tasks: TaskT[]; waiting_on_other: number; shipment: ShipmentT | null;
	documents: { done: number; total: number }; payments: PaySummary; activity: ActivityT[]; server_time: string;
}

export interface ProofT {
	id: string; step_id: string; kind: string; amount: string; currency: string; paid_on: string; bank_reference: string | null;
	status: string; received_amount: string | null; seller_note: string | null; file_name: string | null; created_at: string; decided_at: string | null;
}
export interface StepT {
	id: string; position: number; label: string; percent: number; amount: string; currency: string; trigger: string; status: string;
	due_at: string | null; confirmed_amount: string; reference: string; overdue: boolean; proofs: ProofT[];
}
export interface BankView { holder: string; bank: string; account: string; swift: string; currency: string; country: string }
export interface InstructionsT {
	shared: boolean; version?: number; shared_at?: string; details?: BankView | null; needs_ack?: boolean;
	changed_recently?: boolean; acknowledged?: boolean; reference?: string;
}
export interface RefundT {
	id: string; amount: string; currency: string; status: string; sent_on: string | null; bank_reference: string | null;
	confirmed_at: string | null; created_at: string; dispute_id: string | null;
}
export interface PaymentsT {
	summary: PaySummary; steps: StepT[]; instructions: InstructionsT; refunds: RefundT[]; activity: ActivityT[];
	my_side: Side; payment_on_hold: boolean; payment_terms: string; payment_method: string;
}
export interface PaySettings {
	methods: string[]; usual_terms: string | null; storage_mode: 'per_deal' | 'template'; require_reauth: boolean;
	show_only_after_deal: boolean; change_warning_hours: number; details: BankView | null; details_changed_at: string | null;
}

export interface DocFile {
	id: string; version: number; is_draft: boolean; file_name: string; size: number; mime: string; issue_date: string | null;
	reference_no: string | null; uploaded_side: Side; created_at: string; accepted_by_buyer: boolean; accepted_by_seller: boolean;
}
export interface DocIssue { id: string; rule: string; status: string; detail: Record<string, unknown> | string | null }
export interface DocSlot {
	id: string; code: string; phase: string; provider: string; uploader: string; required: boolean; status: string; due_at: string | null;
	needs_acceptance: boolean; can_upload: boolean; file: DocFile | null; issues: DocIssue[];
}
export interface DocsT { items: DocSlot[]; progress: { done: number; total: number }; phases: string[]; customs_checklist: string; my_side: Side }

export interface DisputeEvent { id: number; kind: string; text: string | null; at: string; actor_side: Side | 'staff' | null }
export interface EvidenceT { id: string; side: string; kind: string; name: string; mime: string; note: string | null; created_at: string }
export interface ProposalT {
	id: string; outcome: string; amount: string | null; currency: string; reason: string; buyer_decision: string | null;
	seller_decision: string | null; decide_by: string | null; superseded: boolean; created_at: string;
}
export interface DisputeRow {
	id: string; number: string; order_id: string; order_number: string; kind: string; status: string; raised_by: Side; my_side: Side;
	preferred_outcome: string; amount_affected: string | null; currency: string; response_due_at: string | null; sent_at: string | null;
	resolved_at: string | null; resolution: string | null; created_at: string;
}
export interface DisputeT extends DisputeRow {
	description: string; reply_text: string | null; replied_at: string | null; snapshot_sha256: string | null; events: DisputeEvent[];
	evidence: EvidenceT[]; proposal: ProposalT | null; proposals: ProposalT[]; can_reply: boolean; note: string;
}

export interface ReviewDraft {
	id: string; status: string; quality: number | null; as_described: number | null; communication: number | null;
	shipping_time: number | null; would_order_again: string | null; title: string | null; body: string | null; photos: string[];
	show_name: boolean; published_at: string | null; public_id: string | null;
}
export interface ReviewT { eligible: boolean; reason: string | null; review: ReviewDraft | null; can_edit: boolean }
export interface TasksT { items: TaskT[]; server_time: string }
export interface MeT { role: Role; company: { id: string; legal_name?: string; name?: string } | null }
