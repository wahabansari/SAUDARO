export interface MeT {
	profile: { id: string; email: string | null; full_name: string; job_title: string | null; phone: string | null; avatar_path: string | null; avatar_url: string | null; display_currency: string; language: string; time_zone: string };
	company: { id: string; legal_name: string; kind: string; status: string } | null;
	role: 'owner' | 'admin' | 'sales' | 'viewer' | null;
}
export interface CompanyT {
	id: string; legal_name: string; kind: 'importer' | 'exporter' | 'both'; country: string; city: string | null; address: string | null;
	website: string | null; registration_no_masked: string | null; tax_no_masked: string | null; status: string;
}
export interface MemberT { user_id: string; full_name: string; email: string | null; role: 'owner' | 'admin' | 'sales' | 'viewer'; joined_at: string }
export interface InvitationT { id: string; email: string; role: 'admin' | 'sales' | 'viewer'; expires_at: string; created_at: string }
export interface PrefT { event_key: string; email_enabled: boolean }
export const PREF_LABELS: Record<string, [string, string]> = {
	team_invitations: ['Team invitations', 'Someone invites you to a company, or accepts your invitation.'],
	team_changes: ['Team changes', 'Members join, leave, or change role.'],
	company_verification: ['Verification', 'Decisions on your verification papers and certificates.'],
	product_updates: ['Products', 'Your products are published, hidden or taken down.'],
	rfq_updates: ['RFQs and quotations', 'New matching RFQs, quotations received, questions and answers.'],
	messages: ['Messages', 'A message waited unread for 10 minutes.'],
	offers: ['Offers and deals', 'Offers, counters and accepted deals.'],
	samples: ['Samples', 'Sample requests and shipping updates.'],
	orders: ['Orders', 'Order created, production, shipping, documents and completion.'],
	payments: ['Payments', 'Payment due, proofs, confirmations, changed bank details and refunds.'],
	disputes: ['Disputes', 'Dispute opened, replies, staff proposals and decisions.']
};
export const ROLE_TEXT: Record<string, string> = {
	owner: 'Owner: everything, including roles and ownership.',
	admin: 'Admin: company, store, team and verification.',
	sales: 'Sales: quotations, chats and samples. Cannot accept a deal.',
	viewer: 'Viewer: read only.'
};
