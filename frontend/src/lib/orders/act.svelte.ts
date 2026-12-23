/** One action of a form or dialog: sends the call with an Idempotency-Key, never changes the screen before the server answers. */
import { invalidateAll } from '$app/navigation';
import { call, upload, ApiFail, describe } from '$lib/rfq/client';
import { toasts } from '$lib/market/state.svelte';
import { M5_MESSAGES, PLAN_CODES } from '$lib/m5/format';
import { planLimit } from '$lib/m5/plan.svelte';

const MESSAGES: Record<string, string> = {
	ORDER_BAD_STATE: 'This order has changed. We refreshed it.',
	DISPUTE_OPEN: 'A problem is open on this order.',
	STEP_NOT_DUE: 'This step is not open yet.',
	STEP_ON_HOLD: 'This step is on hold because of a problem report.',
	PROOF_PENDING: 'You already sent proof. Wait for the seller or withdraw it first.',
	PROOF_REUSED: 'This receipt was already used on another payment.',
	INSTRUCTIONS_NOT_SHARED: 'The seller has not shared payment details yet.',
	ACK_REQUIRED: 'Confirm the changed payment details by phone first.',
	MILESTONE_ORDER: 'Do the earlier step first.',
	REFUND_BAD_STATE: 'This refund has already changed. We refreshed it.',
	REVIEW_EXISTS: 'You already reviewed this order.',
	REVIEW_LOCKED: 'The 24 hour edit time ended.',
	REVIEW_CONTACT_INFO: 'Remove phone numbers, emails and links.',
	REPLY_EXISTS: 'You already replied.',
	ZIP_TOO_LARGE: 'Too large for one ZIP. Download the files one by one.',
	HOLDER_NAME_MISMATCH: 'The account name must match your verified company name.',
	IDEMPOTENCY_CONFLICT: 'Already done.',
	FORBIDDEN: 'Your role cannot do this.',
	OFFLINE: 'You are offline. Connect to continue.'
};
/** Codes after which the page data is stale and must be loaded again. */
const REFRESH = new Set(['INVOICE_LOCKED', 'ORDER_BAD_STATE', 'STEP_NOT_DUE', 'STEP_ON_HOLD', 'PROOF_PENDING', 'REFUND_BAD_STATE', 'MILESTONE_ORDER', 'IDEMPOTENCY_CONFLICT', 'DISPUTE_OPEN', 'ACK_REQUIRED']);

export function explain(e: unknown): string {
	if (e instanceof ApiFail && MESSAGES[e.code]) return MESSAGES[e.code];
	if (e instanceof ApiFail && !PLAN_CODES.has(e.code) && M5_MESSAGES[e.code]) return M5_MESSAGES[e.code];
	return describe(e);
}

export class Act {
	busy = $state(false);
	error = $state<string | null>(null);
	code = $state<string | null>(null);
	fields = $state<Record<string, string>>({});
	/** Extra data some errors carry, for example the open issues of `ISSUES_OPEN`. */
	extra = $state<Record<string, unknown>>({});
	requestId = $state<string | null>(null);
	private key = crypto.randomUUID();

	reset() {
		this.error = null;
		this.code = null;
		this.fields = {};
		this.extra = {};
		this.requestId = null;
	}
	/** Runs the call. Returns the answer, or null after an error (which is then in `error`, `fields` and `code`). */
	async run<T>(method: string, path: string, body?: unknown, done?: string): Promise<T | null> {
		if (this.busy) return null;
		this.busy = true;
		this.reset();
		try {
			const out = await call<T>(method, path, body, { 'idempotency-key': this.key });
			this.key = crypto.randomUUID();
			if (done) toasts.push(done);
			await invalidateAll();
			return out;
		} catch (e) {
			this.fail(e);
			return null;
		} finally {
			this.busy = false;
		}
	}
	/** A file goes first to /uploads and gives a token the real call sends. */
	async stage(purpose: string, file: File): Promise<{ file_token: string; name: string } | null> {
		try {
			return await upload<{ file_token: string; name: string }>(`uploads?purpose=${purpose}`, file);
		} catch (e) {
			this.fail(e);
			return null;
		}
	}
	fail(e: unknown) {
		this.error = explain(e);
		if (e instanceof ApiFail) {
			this.code = e.code;
			this.fields = e.fields;
			this.extra = e.extra;
			this.requestId = e.status >= 500 ? e.requestId : null;
			if (PLAN_CODES.has(e.code)) planLimit.show(e.code, e.message, e.extra);
			// A 4xx answer was not stored, so a fresh key is safe. After a network error or a 5xx the first call may have landed: keep the key.
			if (e.status >= 400 && e.status < 500) this.key = crypto.randomUUID();
			if (REFRESH.has(e.code)) {
				toasts.push(this.error);
				void invalidateAll();
			}
		}
	}
}

/** Opens a receipt, document or evidence file through a fresh signed link. Only after a real click. */
export async function openLink(path: string): Promise<string | null> {
	try {
		const r = await call<{ url: string }>('GET', path);
		window.open(r.url, '_blank', 'noopener,noreferrer');
		return null;
	} catch (e) {
		return e instanceof ApiFail && e.status === 404 ? 'Link could not open. Try again.' : 'Link could not open. Try again.';
	}
}
