/** Reads a failed API answer from the browser side of the BFF. Nothing here logs form values. */
export interface ApiFail { status: number; code: string; message: string; fields: Record<string, string>; requestId: string | null; retryAfter: number | null }

export async function readFail(res: Response): Promise<ApiFail> {
	let body: { error?: { code?: string; message?: string; request_id?: string; retry_after?: number; field_errors?: unknown } } | null = null;
	try {
		body = await res.json();
	} catch {
		body = null;
	}
	const err = body?.error;
	const fields: Record<string, string> = {};
	const raw = err?.field_errors;
	if (Array.isArray(raw)) {
		for (const f of raw as Array<{ field?: string; message?: string }>) if (f.field && f.message) fields[f.field.replace(/^body\./, '')] = f.message;
	} else if (raw && typeof raw === 'object') {
		for (const [k, v] of Object.entries(raw)) if (typeof v === 'string') fields[k.replace(/^body\./, '')] = v;
	}
	const header = Number(res.headers.get('retry-after'));
	return {
		status: res.status,
		code: err?.code ?? 'REQUEST_FAILED',
		message: err?.message ?? 'Something went wrong. Please try again.',
		fields,
		requestId: err?.request_id ?? null,
		retryAfter: typeof err?.retry_after === 'number' ? err.retry_after : header > 0 ? header : null
	};
}

export const OFFLINE: ApiFail = { status: 0, code: 'OFFLINE', message: 'You seem to be offline. Check your connection and try again.', fields: {}, requestId: null, retryAfter: null };

/** A rate limit message with the wait time. */
export function waitText(f: ApiFail): string {
	if (!f.retryAfter) return 'Too many requests. Try again in a moment.';
	return f.retryAfter >= 90 ? `Too many requests. Try again in ${Math.ceil(f.retryAfter / 60)} minutes.` : `Too many requests. Try again in ${f.retryAfter} seconds.`;
}
