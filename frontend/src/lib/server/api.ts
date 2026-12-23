import { env } from '$env/dynamic/private';

export type FieldErrors = Record<string, string>;

/** Error from the backend, already in the standard envelope. */
export class ApiError extends Error {
	constructor(
		readonly status: number,
		readonly code: string,
		message: string,
		readonly requestId: string | null = null,
		readonly fieldErrors: FieldErrors = {},
		readonly retryAfter: number | null = null
	) {
		super(message);
	}
}

const TIMEOUT_MS = 15_000;

function baseUrl(): string {
	return (env.API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
}

export interface CallOptions {
	method?: string;
	body?: unknown;
	token?: string | null;
	ip?: string | null;
	requestId?: string;
}

function toApiError(status: number, payload: unknown, headers: Headers): ApiError {
	const err = (payload as { error?: Record<string, unknown> } | null)?.error;
	const retryHeader = Number(headers.get('retry-after'));
	const retry = typeof err?.retry_after === 'number' ? err.retry_after : retryHeader > 0 ? retryHeader : null;
	const raw = err?.field_errors;
	const fields: FieldErrors = {};
	if (Array.isArray(raw)) {
		for (const item of raw as Array<{ field?: string; message?: string }>) {
			if (item.field && item.message) fields[item.field] = item.message;
		}
	} else if (raw && typeof raw === 'object') {
		for (const [k, v] of Object.entries(raw)) if (typeof v === 'string') fields[k] = v;
	}
	return new ApiError(
		status,
		typeof err?.code === 'string' ? err.code : 'REQUEST_FAILED',
		typeof err?.message === 'string' ? err.message : 'Something went wrong. Please try again.',
		typeof err?.request_id === 'string' ? err.request_id : null,
		fields,
		retry
	);
}

/** Calls the FastAPI service. Never follows redirects, never forwards browser headers. */
export async function callApi<T>(path: string, opts: CallOptions = {}): Promise<T> {
	const headers: Record<string, string> = { accept: 'application/json' };
	if (opts.body !== undefined) headers['content-type'] = 'application/json';
	if (opts.token) headers.authorization = `Bearer ${opts.token}`;
	if (opts.ip) headers['x-forwarded-for'] = opts.ip;
	if (opts.requestId) headers['x-request-id'] = opts.requestId;
	let res: Response;
	try {
		res = await fetch(baseUrl() + path, {
			method: opts.method ?? (opts.body === undefined ? 'GET' : 'POST'),
			headers,
			body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
			redirect: 'error',
			signal: AbortSignal.timeout(TIMEOUT_MS)
		});
	} catch {
		throw new ApiError(503, 'UNAVAILABLE', 'We could not reach the server. Please try again.');
	}
	if (res.status === 204) return undefined as T;
	let payload: unknown = null;
	try {
		payload = await res.json();
	} catch {
		payload = null;
	}
	if (!res.ok) throw toApiError(res.status, payload, res.headers);
	return payload as T;
}

export interface SessionPayload {
	access_token: string;
	refresh_token: string;
	expires_in: number;
	mfa?: 'none' | 'required' | 'setup';
	must_reenroll?: boolean;
}
