import type { PageServerLoad } from './$types';
import { error, redirect } from '@sveltejs/kit';
import { ApiError } from '$lib/server/api';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { Rfq } from '$lib/rfq/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	const id = ctx.params.id;
	if (!/^[0-9a-f-]{36}$/.test(id)) error(404, 'Not found');
	try {
		const [rfq, me] = await Promise.all([mine<Rfq>(ctx, `/v1/rfqs/${id}`), mine<{ role: string | null }>(ctx, '/v1/me')]);
		if (!['draft', 'open'].includes(rfq.status)) redirect(303, `/rfqs/${id}`);
		return { rfq, role: me.role ?? 'viewer', canBilling: ['owner', 'admin'].includes(me.role ?? '') };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) error(404, 'Not found');
		throw e;
	}
};
