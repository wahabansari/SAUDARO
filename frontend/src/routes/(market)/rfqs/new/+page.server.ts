import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import { ApiError } from '$lib/server/api';

interface PrefillOut { kind: string; fields: { product_name?: string; hs_code?: string; quantity?: string; unit?: string; incoterm?: string; destination_country?: string; unit_price?: { amount: string; currency: string } } }

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const me = await mine<{ role: string | null; company: { kind?: string } | null }>(ctx, '/v1/me');
	// A calculator or HS finder link carries a short lived token. It fills the form but never blocks it.
	const token = ctx.url.searchParams.get('prefill') ?? '';
	let prefill: { token: string; fields: Record<string, string> } | null = null;
	let prefillGone = false;
	if (/^[A-Za-z0-9_-]{22}$/.test(token)) {
		try {
			const res = await mine<PrefillOut>(ctx, `/v1/prefills/${token}`);
			const f = res.fields;
			const fields: Record<string, string> = {};
			if (f.product_name) fields.product_name = f.product_name;
			if (f.hs_code) fields.hs_code = f.hs_code;
			if (f.quantity) fields.quantity = f.quantity;
			if (f.unit) fields.unit = f.unit;
			if (f.incoterm) fields.incoterm = f.incoterm;
			if (f.destination_country) fields.dest_country = f.destination_country;
			if (f.unit_price) { fields.target_price = f.unit_price.amount; fields.target_currency = f.unit_price.currency; }
			prefill = { token, fields };
		} catch (e) {
			if (e instanceof ApiError && [404, 410, 422].includes(e.status)) prefillGone = true;
			else throw e;
		}
	}
	return { role: me.role ?? 'viewer', canBilling: ['owner', 'admin'].includes(me.role ?? ''), hasCompany: me.company !== null, prefill, prefillGone };
};
