import { requestStepUp } from '$lib/security/stepup.svelte';
import { endUpload, progressUpload, startUpload } from './uploads.svelte';

/** Browser side calls to the API through the site's own proxy. Components use these, never fetch directly. */
export interface FieldErrors { [field: string]: string }

export class ApiFail extends Error {
	constructor(
		readonly status: number,
		readonly code: string,
		message: string,
		readonly fields: FieldErrors = {},
		readonly requestId: string | null = null,
		readonly retryAfter: number | null = null,
		readonly extra: Record<string, unknown> = {}
	) {
		super(message);
	}
}

function parse(status: number, payload: unknown, headers: Headers): ApiFail {
	const err = (payload as { error?: Record<string, unknown> } | null)?.error ?? {};
	const fields: FieldErrors = {};
	if (Array.isArray(err.field_errors)) {
		for (const f of err.field_errors as Array<{ field?: string; message?: string }>) {
			if (f.field && f.message) fields[f.field] = f.message;
		}
	}
	const retry = Number(headers.get('retry-after'));
	const { field_errors: _f, code: _c, message: _m, request_id: _r, retry_after: _t, ...extra } = err;
	return new ApiFail(
		status,
		typeof err.code === 'string' ? err.code : 'REQUEST_FAILED',
		status >= 500 ? 'Something went wrong on our side. Please try again.' : typeof err.message === 'string' ? err.message : 'That did not work. Please try again.',
		fields,
		typeof err.request_id === 'string' ? err.request_id : null,
		typeof err.retry_after === 'number' ? err.retry_after : retry > 0 ? retry : null,
		extra
	);
}

/** Sends the request. If the API asks for a fresh authenticator code, the shared prompt opens and the request is
 * sent once more after the code is accepted, so no page has to handle this itself. */
export async function call<T>(method: string, path: string, body?: unknown, extra: Record<string, string> = {}): Promise<T> {
	try {
		return await send<T>(method, path, body, extra);
	} catch (e) {
		if (e instanceof ApiFail && e.status === 403 && e.code === 'mfa_required' && typeof window !== 'undefined') {
			if (await requestStepUp()) return await send<T>(method, path, body, extra);
		}
		throw e;
	}
}

async function send<T>(method: string, path: string, body?: unknown, extra: Record<string, string> = {}): Promise<T> {
	let res: Response;
	try {
		res = await fetch(`/api/v1/${path}`, {
			method,
			headers: { ...(body === undefined ? {} : { 'content-type': 'application/json' }), ...extra },
			body: body === undefined ? undefined : JSON.stringify(body)
		});
	} catch {
		throw new ApiFail(0, 'OFFLINE', 'You seem to be offline. Please check your connection and try again.');
	}
	return finish<T>(res);
}

export interface UploadOptions {
	/** Called with 0–100 while the bytes go up. */
	onProgress?: (percent: number) => void;
	/** Abort to cancel the upload. */
	signal?: AbortSignal;
}

export async function upload<T>(path: string, file: File, fields: Record<string, string> = {}, opts: UploadOptions = {}): Promise<T> {
	const form = new FormData();
	for (const [k, v] of Object.entries(fields)) form.set(k, v);
	form.set('file', file);
	const id = startUpload(file.name);
	let res: Response;
	try {
		res = await sendWithProgress(`/api/v1/${path}`, form, {
			signal: opts.signal,
			onProgress: (n) => {
				progressUpload(id, n);
				opts.onProgress?.(n);
			}
		});
	} catch (e) {
		if (e instanceof ApiFail) throw e;
		throw new ApiFail(0, 'OFFLINE', 'The upload did not finish. Check your connection and try again.');
	} finally {
		endUpload(id);
	}
	return finish<T>(res);
}

/** XMLHttpRequest is the only browser API that reports upload progress. */
function sendWithProgress(url: string, body: FormData, { onProgress, signal }: UploadOptions): Promise<Response> {
	return new Promise((resolve, reject) => {
		const xhr = new XMLHttpRequest();
		xhr.open('POST', url);
		xhr.timeout = 180_000;
		xhr.ontimeout = () => reject(new Error('timeout'));
		xhr.upload.onprogress = (e) => {
			if (e.lengthComputable) onProgress?.(Math.min(100, Math.round((e.loaded / e.total) * 100)));
		};
		xhr.onload = () => {
			const headers = new Headers();
			for (const line of xhr.getAllResponseHeaders().trim().split(/\r?\n/)) {
				const i = line.indexOf(':');
				if (i > 0) headers.append(line.slice(0, i).trim(), line.slice(i + 1).trim());
			}
			resolve(new Response(xhr.status === 204 ? null : xhr.responseText, { status: xhr.status, headers }));
		};
		xhr.onerror = () => reject(new Error('network'));
		xhr.onabort = () => reject(new ApiFail(0, 'ABORTED', 'Upload cancelled.'));
		signal?.addEventListener('abort', () => xhr.abort(), { once: true });
		if (signal?.aborted) return xhr.abort();
		xhr.send(body);
	});
}

async function finish<T>(res: Response): Promise<T> {
	if (res.status === 204) return undefined as T;
	let payload: unknown = null;
	try {
		payload = await res.json();
	} catch {
		payload = null;
	}
	if (!res.ok) {
		if (res.status === 401 && typeof location !== 'undefined') {
			location.assign(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
		}
		throw parse(res.status, payload, res.headers);
	}
	return payload as T;
}

/** A readable sentence for the error, adding the wait for a rate limit. */
export function describe(e: unknown): string {
	if (!(e instanceof ApiFail)) return 'Something went wrong. Please try again.';
	if (e.status === 429) return `Slow down for a moment${e.retryAfter ? `. Try again in ${e.retryAfter} seconds` : ''}.`;
	return CODES[e.code] ?? e.message;
}

const CODES: Record<string, string> = {
	mfa_required: 'Confirm it is you with the code from your authenticator app.',
	mfa_setup_required: 'Your role needs two-step verification. Set it up in Account, then Security.',
	mfa_cannot_disable: 'Your role needs two-step verification, so it cannot be turned off.',
	RFQ_NOT_OPEN: 'This RFQ is no longer open.',
	RFQ_LOCKED_FIELD: 'These fields are locked because stores have quoted.',
	NOT_MATCHED: 'This RFQ is limited to other stores.',
	NO_STORE: 'Create and publish your store to quote.',
	QUOTE_EXISTS: 'Your store already sent a quotation. Revise it instead.',
	ATTACHMENT_LIMIT: 'An RFQ can have 8 files at most.',
	RFQ_LIMIT: 'You can have 50 open RFQs at once.'
};
