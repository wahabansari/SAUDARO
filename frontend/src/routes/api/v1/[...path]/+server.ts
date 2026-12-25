import { error, type RequestHandler } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';
import { keepFlag, readTokens, refreshSession, secondsLeft, setGate, setSession } from '$lib/server/session';

/** Only these backend paths are reachable from the browser. */
// `session`: the answer holds new tokens (after a code was accepted). They go into the cookies and never reach the page.
const ALLOW: Array<{ methods: string[]; pattern: RegExp; open?: boolean; upload?: boolean; long?: boolean; session?: boolean }> = [
	{ methods: ['GET', 'PATCH'], pattern: /^me$/ },
	{ methods: ['GET', 'PUT'], pattern: /^me\/notification-preferences$/ },
	{ methods: ['GET', 'PUT'], pattern: /^company$/ },
	{ methods: ['POST'], pattern: /^company\/reveal-numbers$/ },
	{ methods: ['GET'], pattern: /^company\/members$/ },
	{ methods: ['PATCH', 'DELETE'], pattern: /^company\/members\/[0-9a-f-]{36}$/ },
	{ methods: ['GET', 'POST'], pattern: /^company\/invitations$/ },
	{ methods: ['DELETE'], pattern: /^company\/invitations\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^fx-rates$/, open: true },
	{ methods: ['POST'], pattern: /^auth\/change-password$/ },
	// Two-step verification and the Security tab.
	{ methods: ['GET'], pattern: /^security\/(overview|events|sessions)$/ },
	{ methods: ['POST'], pattern: /^security\/(mfa\/enroll|recovery-codes|sessions\/revoke-others|mfa\/disable)$/ },
	{ methods: ['POST'], pattern: /^security\/mfa\/(verify|verify-enrollment)$/, session: true },
	{ methods: ['GET', 'PATCH'], pattern: /^company\/security$/ },
	// Module 2. "open" routes answer guests too: they are sent without a token when nobody is signed in.
	{ methods: ['GET'], pattern: /^(products|stores|categories|home|verification\/levels)$/, open: true },
	{ methods: ['GET'], pattern: /^(products|stores)\/[a-z0-9-]+(\/[a-z0-9-]+)?(\/(products|reviews|passport|tiers))?$/, open: true },
	{ methods: ['POST'], pattern: /^products\/[a-z0-9-]+\/[a-z0-9-]+\/view$/, open: true },
	{ methods: ['POST'], pattern: /^products\/[a-z0-9-]+\/[a-z0-9-]+\/documents\/[0-9a-f-]{36}\/link$/ },
	{ methods: ['GET'], pattern: /^me\/saved\/(stores|products)$/ },
	{ methods: ['PUT', 'DELETE'], pattern: /^me\/saved\/(stores\/[a-z0-9-]+|products\/[0-9a-f-]{36})$/ },
	{ methods: ['GET', 'PUT', 'DELETE'], pattern: /^me\/compare$/ },
	{ methods: ['POST'], pattern: /^reports$/ },
	// Module 3: RFQs and quotations. The public board and private links answer guests too.
	{ methods: ['GET'], pattern: /^board$/, open: true },
	{ methods: ['GET'], pattern: /^board\/RFQ-\d{4}-\d{5}$/, open: true },
	{ methods: ['GET'], pattern: /^board\/RFQ-\d{4}-\d{5}\/attachments\/[0-9a-f-]{36}\/link$/, open: true },
	{ methods: ['GET'], pattern: /^rfqs\/link\/[A-Za-z0-9_-]{16,100}$/, open: true },
	{ methods: ['GET', 'POST'], pattern: /^rfqs$/ },
	{ methods: ['GET'], pattern: /^rfqs\/for-me$/ },
	{ methods: ['POST'], pattern: /^rfqs\/match-preview$/ },
	{ methods: ['GET', 'PATCH'], pattern: /^rfqs\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^rfqs\/[0-9a-f-]{36}\/(publish|rotate-link|extend|close|cancel|invites|questions|quotes)$/ },
	{ methods: ['GET'], pattern: /^rfqs\/[0-9a-f-]{36}\/(quotes|compare|questions|my-questions)$/ },
	{ methods: ['POST'], pattern: /^rfqs\/[0-9a-f-]{36}\/questions\/[0-9a-f-]{36}\/answer$/ },
	{ methods: ['POST'], pattern: /^rfqs\/[0-9a-f-]{36}\/attachments$/, upload: true },
	{ methods: ['DELETE'], pattern: /^rfqs\/[0-9a-f-]{36}\/attachments\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^rfqs\/[0-9a-f-]{36}\/attachments\/[0-9a-f-]{36}\/link$/ },
	{ methods: ['PATCH'], pattern: /^quotes\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^quotes\/[0-9a-f-]{36}\/withdraw$/ },
	{ methods: ['POST'], pattern: /^quotes\/[0-9a-f-]{36}\/file$/, upload: true },
	{ methods: ['POST'], pattern: /^rfqs\/[0-9a-f-]{36}\/request-details$/ },
	// Module 3: chats, offers, deals, samples, notifications.
	{ methods: ['GET', 'POST'], pattern: /^threads$/ },
	{ methods: ['GET'], pattern: /^threads\/[0-9a-f-]{36}$/ },
	{ methods: ['GET', 'POST'], pattern: /^threads\/[0-9a-f-]{36}\/(messages|offers)$/ },
	{ methods: ['DELETE'], pattern: /^threads\/[0-9a-f-]{36}\/messages\/\d{1,18}$/ },
	{ methods: ['POST'], pattern: /^threads\/[0-9a-f-]{36}\/(read|typing)$/ },
	{ methods: ['PUT', 'DELETE'], pattern: /^threads\/[0-9a-f-]{36}\/mute$/ },
	{ methods: ['POST'], pattern: /^threads\/[0-9a-f-]{36}\/files$/, upload: true },
	{ methods: ['GET'], pattern: /^threads\/[0-9a-f-]{36}\/files\/[0-9a-f-]{36}\/link$/ },
	{ methods: ['PUT', 'DELETE'], pattern: /^companies\/[0-9a-f-]{36}\/block$/ },
	{ methods: ['POST'], pattern: /^offers\/[0-9a-f-]{36}\/(accept|withdraw)$/ },
	{ methods: ['GET'], pattern: /^(deals\/[0-9a-f-]{36}|negotiations)$/ },
	{ methods: ['GET', 'POST'], pattern: /^samples$/ },
	{ methods: ['GET'], pattern: /^samples\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^samples\/[0-9a-f-]{36}\/(accept|decline|ship|delivered|cancel)$/ },
	{ methods: ['GET'], pattern: /^(notifications|me\/unread)$/ },
	{ methods: ['POST'], pattern: /^notifications\/read$/ },
	{ methods: ['POST'], pattern: /^me\/avatar$/, upload: true },
	// Module 4: orders, payments, documents, disputes, reviews.
	{ methods: ['GET'], pattern: /^orders$/ },
	{ methods: ['GET'], pattern: /^orders\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^orders\/[0-9a-f-]{36}\/(activity|payments|refunds|documents|review)$/ },
	{ methods: ['GET'], pattern: /^orders\/[0-9a-f-]{36}\/documents\.zip$/, long: true },
	{ methods: ['GET'], pattern: /^me\/tasks$/ },
	{ methods: ['POST'], pattern: /^uploads$/, upload: true },
	{ methods: ['PATCH'], pattern: /^orders\/[0-9a-f-]{36}\/production$/ },
	{ methods: ['PUT'], pattern: /^orders\/[0-9a-f-]{36}\/(shipment|review)$/ },
	{ methods: ['POST'], pattern: /^orders\/[0-9a-f-]{36}\/(inspection|shipping-instructions|ship|delivered|goods-received|cancel|disputes|review\/publish)$/ },
	{ methods: ['POST'], pattern: /^orders\/[0-9a-f-]{36}\/payment-instructions(\/(ack|reveal))?$/ },
	{ methods: ['POST'], pattern: /^orders\/[0-9a-f-]{36}\/documents\/[a-z_]{3,40}\/files$/ },
	{ methods: ['GET', 'PUT'], pattern: /^payment-settings$/ },
	{ methods: ['POST'], pattern: /^me\/reauth$/ },
	{ methods: ['POST'], pattern: /^payment-steps\/[0-9a-f-]{36}\/(proofs|lc-paid)$/ },
	{ methods: ['DELETE'], pattern: /^payment-proofs\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^payment-proofs\/[0-9a-f-]{36}\/decision$/ },
	{ methods: ['GET'], pattern: /^(payment-proofs|order-document-files)\/[0-9a-f-]{36}\/link$/ },
	{ methods: ['POST'], pattern: /^refunds\/[0-9a-f-]{36}\/(sent|confirm|dispute)$/ },
	{ methods: ['POST'], pattern: /^order-documents\/[0-9a-f-]{36}\/accept$/ },
	{ methods: ['POST'], pattern: /^order-document-issues\/[0-9a-f-]{36}\/acknowledge$/ },
	{ methods: ['GET'], pattern: /^disputes$/ },
	{ methods: ['GET', 'PATCH'], pattern: /^disputes\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^disputes\/[0-9a-f-]{36}\/(send|evidence|reply|request-review|proposal\/decision|agree|withdraw)$/ },
	{ methods: ['DELETE'], pattern: /^disputes\/[0-9a-f-]{36}\/evidence\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^disputes\/[0-9a-f-]{36}\/evidence\/[0-9a-f-]{36}\/link$/ },
	{ methods: ['PATCH'], pattern: /^reviews\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^reviews\/[0-9a-f-]{36}\/(reply|report)$/ },
	// Module 5: invoices, plans, bulk upload, sharing, referral.
	{ methods: ['GET', 'POST'], pattern: /^invoices$/ },
	{ methods: ['GET'], pattern: /^invoices\/(received|summary|eligible-orders)$/ },
	{ methods: ['POST'], pattern: /^invoices\/calculate$/ },
	{ methods: ['GET', 'PATCH', 'DELETE'], pattern: /^invoices\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^invoices\/[0-9a-f-]{36}\/(events|preview\.pdf)$/, long: true },
	{ methods: ['POST'], pattern: /^invoices\/[0-9a-f-]{36}\/(send|resend|pdf-link|duplicate|accept|mark-paid|void|credit-note)$/ },
	{ methods: ['GET', 'PUT'], pattern: /^invoice-settings$/ },
	{ methods: ['PUT'], pattern: /^brand-assets\/(logo|signature|stamp)$/, upload: true },
	{ methods: ['DELETE'], pattern: /^brand-assets\/(logo|signature|stamp)$/ },
	{ methods: ['GET'], pattern: /^public\/plans$/, open: true },
	{ methods: ['GET'], pattern: /^me\/plan$/ },
	{ methods: ['POST'], pattern: /^plan-requests$/ },
	{ methods: ['DELETE'], pattern: /^plan-requests\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^product-imports(\/template\.(xlsx|csv))?$/, long: true },
	{ methods: ['POST'], pattern: /^product-imports$/, upload: true, long: true },
	{ methods: ['GET', 'DELETE'], pattern: /^product-imports\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^product-imports\/[0-9a-f-]{36}\/(rows|errors\.csv)$/ },
	{ methods: ['PATCH'], pattern: /^product-imports\/[0-9a-f-]{36}\/rows\/\d{1,4}$/ },
	{ methods: ['POST'], pattern: /^product-imports\/[0-9a-f-]{36}\/(publish|rows\/\d{1,4}\/skip)$/ },
	{ methods: ['GET', 'PUT'], pattern: /^stores\/me\/share$/ },
	{ methods: ['GET'], pattern: /^stores\/me\/share\/(qr\.svg|qr\.png|stats)$/ },
	{ methods: ['GET'], pattern: /^referral(\/share-text|\/invitations)?$/ },
	{ methods: ['POST'], pattern: /^referral\/invitations(\/[0-9a-f-]{36}\/resend)?$/ },
	{ methods: ['DELETE'], pattern: /^referral\/invitations\/[0-9a-f-]{36}$/ },
	{ methods: ['GET', 'POST'], pattern: /^history-claims$/ },
	{ methods: ['GET', 'DELETE'], pattern: /^history-claims\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^history-claims\/[0-9a-f-]{36}\/files$/, upload: true },
	{ methods: ['GET'], pattern: /^exports\/(invoices|orders)\.csv$/, long: true },
	// Module 6: tools, guides and help. Public routes answer guests without a token.
	{ methods: ['GET'], pattern: /^public\/(site-config|fx-rates|incoterms|faqs|help\/topics|help\/search|hs\/groups|hs\/search|hs\/suggest|tariffs\/countries|ports|content-index|tools\/landed-cost\/options)$/, open: true },
	{ methods: ['GET'], pattern: /^public\/(hs\/[0-9. ]{6,8}|glossary(\/[a-z0-9-]{1,80})?|help\/articles\/[a-z0-9-]{3,80})$/, open: true },
	{ methods: ['POST'], pattern: /^public\/(tools\/landed-cost\/calculate|tools\/prefills|feedback|support\/tickets)$/, open: true },
	{ methods: ['POST'], pattern: /^public\/support\/attachments$/, open: true, upload: true },
	{ methods: ['GET'], pattern: /^prefills\/[A-Za-z0-9_-]{22}$/ },
	{ methods: ['GET', 'PUT'], pattern: /^me\/preferences$/ },
	{ methods: ['PUT'], pattern: /^me\/consent$/ },
	{ methods: ['GET', 'POST'], pattern: /^me\/landed-cost-estimates$/ },
	{ methods: ['GET', 'DELETE'], pattern: /^me\/landed-cost-estimates\/[0-9a-f-]{36}$/ },
	// Seller area: store, products, certificates, verification.
	{ methods: ['GET', 'POST', 'PATCH'], pattern: /^store$/ },
	{ methods: ['POST'], pattern: /^store\/(publish|unpublish)$/ },
	{ methods: ['POST'], pattern: /^store\/(logo|cover)$/, upload: true },
	{ methods: ['GET'], pattern: /^store\/stats$/ },
	{ methods: ['GET', 'POST'], pattern: /^store\/products$/ },
	{ methods: ['GET', 'PATCH', 'DELETE'], pattern: /^store\/products\/[0-9a-f-]{36}$/ },
	{ methods: ['POST'], pattern: /^store\/products\/[0-9a-f-]{36}\/(publish|unpublish)$/ },
	{ methods: ['PUT'], pattern: /^store\/products\/[0-9a-f-]{36}\/(specs|tiers|images\/order)$/ },
	{ methods: ['POST'], pattern: /^store\/products\/[0-9a-f-]{36}\/(images|documents)$/, upload: true },
	{ methods: ['DELETE'], pattern: /^store\/products\/[0-9a-f-]{36}\/(images|documents)\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^store\/certificates$/ },
	{ methods: ['POST'], pattern: /^store\/certificates$/, upload: true },
	{ methods: ['DELETE'], pattern: /^store\/certificates\/[0-9a-f-]{36}$/ },
	{ methods: ['GET'], pattern: /^store\/verification$/ },
	{ methods: ['POST'], pattern: /^store\/verification\/applications$/ },
	{ methods: ['POST'], pattern: /^store\/verification\/applications\/[0-9a-f-]{36}\/(submit|withdraw)$/ },
	{ methods: ['POST'], pattern: /^store\/verification\/applications\/[0-9a-f-]{36}\/documents$/, upload: true },
	{ methods: ['DELETE'], pattern: /^store\/verification\/applications\/[0-9a-f-]{36}\/documents\/[0-9a-f-]{36}$/ }
];
const MAX_BODY = 1_000_000;
const MAX_UPLOAD = 21_000_000;
const TIMEOUT_MS = 15_000;
const UPLOAD_TIMEOUT_MS = 120_000; // storage can take a while for big photos
const LONG_TIMEOUT_MS = 300_000; // a ZIP streams for as long as the download takes

function fail(status: number, code: string, message: string, requestId: string) {
	return new Response(JSON.stringify({ error: { code, message, request_id: requestId } }), {
		status,
		headers: { 'content-type': 'application/json', 'cache-control': 'no-store' }
	});
}

const handler: RequestHandler = async (event) => {
	const { request, params, cookies, locals } = event;
	const method = request.method;
	const path = params.path ?? '';
	const rule = ALLOW.find((r) => r.pattern.test(path));
	if (!rule || !rule.methods.includes(method)) error(404, 'Not found');

	if (method !== 'GET') {
		if (request.headers.get('origin') !== event.url.origin) {
			return fail(403, 'FORBIDDEN', 'This request is not allowed.', locals.requestId);
		}
		const wanted = rule.upload ? 'multipart/form-data' : 'application/json';
		const sent = request.headers.get('content-type') ?? '';
		// DELETE and body-less POSTs carry no content type, which is fine.
		const hasBody = Number(request.headers.get('content-length') ?? '0') > 0;
		if (hasBody && !sent.startsWith(wanted)) {
			return fail(403, 'FORBIDDEN', 'This request is not allowed.', locals.requestId);
		}
	}
	let body: string | ArrayBuffer | undefined;
	if (method !== 'GET') {
		body = rule.upload ? await request.arrayBuffer() : await request.text();
		const size = typeof body === 'string' ? new TextEncoder().encode(body).length : body.byteLength;
		if (size > (rule.upload ? MAX_UPLOAD : MAX_BODY)) {
			return fail(413, 'PAYLOAD_TOO_LARGE', 'That request is too large.', locals.requestId);
		}
		if (size === 0) body = undefined;
	}
	const idem = request.headers.get('idempotency-key');
	const idemKey = idem && /^[0-9a-f-]{36}$/i.test(idem) ? idem : null;
	const bodyType = rule.upload ? (request.headers.get('content-type') ?? '') : 'application/json';

	let { access, refresh } = readTokens(cookies);
	let ip: string | null = null;
	try {
		ip = event.getClientAddress();
	} catch {
		ip = null;
	}
	if ((!access || secondsLeft(access) <= 60) && refresh) {
		access = await refreshSession(cookies, refresh, ip, locals.requestId);
	}
	if (!access && !rule.open) return fail(401, 'AUTH_SESSION_ENDED', 'Please sign in again.', locals.requestId);

	const target = (env.API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '') + '/v1/' + path + event.url.search;
	const send = (token: string | null) =>
		fetch(target, {
			method,
			body,
			redirect: 'error',
			signal: AbortSignal.timeout(rule.long ? LONG_TIMEOUT_MS : rule.upload ? UPLOAD_TIMEOUT_MS : TIMEOUT_MS),
			headers: {
				accept: 'application/json',
				...(body ? { 'content-type': bodyType } : {}),
				...(token ? { authorization: `Bearer ${token}` } : {}),
				'x-request-id': locals.requestId,
				...(idemKey ? { 'idempotency-key': idemKey } : {}),
				...(ip ? { 'x-forwarded-for': ip } : {})
			}
		});

	let upstream: Response;
	try {
		upstream = await send(access);
		if (upstream.status === 401 && refresh && access) {
			const next = await refreshSession(cookies, refresh, ip, locals.requestId);
			if (next) upstream = await send(next);
		}
	} catch {
		return fail(503, 'UNAVAILABLE', 'We could not reach the server. Please try again.', locals.requestId);
	}
	if (upstream.status === 401 && !rule.open) {
		return fail(401, 'AUTH_SESSION_ENDED', 'Please sign in again.', locals.requestId);
	}
	if (rule.session && upstream.ok) {
		const out = (await upstream.json()) as { access_token: string; refresh_token: string; expires_in: number; recovery_codes?: string[] };
		setSession(cookies, out, keepFlag(cookies));
		setGate(cookies, false);
		return new Response(JSON.stringify({ ok: true, ...(out.recovery_codes ? { recovery_codes: out.recovery_codes } : {}) }), {
			status: 200,
			headers: { 'content-type': 'application/json', 'cache-control': 'no-store' }
		});
	}
	const headers = new Headers({ 'cache-control': 'no-store' });
	const type = upstream.headers.get('content-type');
	if (type) headers.set('content-type', type);
	const disposition = upstream.headers.get('content-disposition');
	if (disposition) headers.set('content-disposition', disposition);
	return new Response(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers });
};

export const GET = handler;
export const POST = handler;
export const PUT = handler;
export const PATCH = handler;
export const DELETE = handler;
