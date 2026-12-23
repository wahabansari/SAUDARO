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
	disputes: ['Disputes', 'Dispute opened, replies, staff proposals and decisions.'],
	new_signin: ['New sign-in alert', 'An email when someone signs in from a device we have not seen. Other security emails are always sent.']
};
export const ROLE_TEXT: Record<string, string> = {
	owner: 'Owner: everything, including roles and ownership.',
	admin: 'Admin: company, store, team and verification.',
	sales: 'Sales: quotations, chats and samples. Cannot accept a deal.',
	viewer: 'Viewer: read only.'
};

export interface SecurityOverviewT {
	mfa: {
		enabled: boolean;
		policy: 'required' | 'recommended' | 'optional';
		grace_until: string | null;
		second_factor_fresh: boolean;
		factors: Array<{ id: string; name: string | null; added_at: string | null; last_used_at: string | null }>;
	};
	recovery_codes: { left: number; total: number };
	password_changed_at: string | null;
	sessions: number;
}
export interface SecurityEventT { id: number | string; type: string; created_at: string; device: string; network: string | null }
export interface SecuritySessionT { id: number | string; device: string; browser: string; network: string | null; last_active: string | null; current: boolean }
export const EVENT_TEXT: Record<string, string> = {
	login_new_device: 'Signed in from a new device',
	password_changed: 'Password changed',
	email_changed: 'Email address changed',
	mfa_enabled: 'Two-step verification turned on',
	mfa_disabled: 'Two-step verification turned off',
	mfa_recovery_used: 'Recovery code used',
	mfa_locked: 'Too many wrong codes, sign-in locked for 15 minutes',
	recovery_codes_regenerated: 'New recovery codes created',
	bank_details_changed: 'Bank details changed',
	session_revoked: 'Signed out of other devices',
	team_member_invited: 'Team member invited'
};
export interface TeamSecurityT { require_team_mfa: boolean; grace_until: string | null; members: Array<{ user_id: string; mfa: 'on' | 'off' | 'grace' }> }
