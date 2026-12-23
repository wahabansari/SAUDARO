import type { PageServerLoad } from './$types';
import { ApiError, callApi } from '$lib/server/api';

export interface Verified { valid: boolean; status: string; doc_type: string; number: string; seller_name: string; issue_date: string; currency: string; total: string; pdf_sha256: string | null }

/** Public page behind the QR code on an invoice. Nothing here depends on who is looking. */
export const load: PageServerLoad = async ({ params, locals, setHeaders }) => {
	setHeaders({ 'cache-control': 'no-store', 'x-robots-tag': 'noindex, nofollow', 'referrer-policy': 'no-referrer' });
	if (!/^[A-Za-z0-9_-]{8,128}$/.test(params.token)) return { found: false as const, doc: null };
	try {
		const doc = await callApi<Verified>(`/v1/public/invoice-verify/${params.token}`, { token: null, requestId: locals.requestId });
		return { found: true as const, doc };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) return { found: false as const, doc: null };
		throw e;
	}
};
