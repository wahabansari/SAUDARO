import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn, mine } from '$lib/server/guard';
import { ApiError } from '$lib/server/api';
import type { SampleT } from '$lib/chat/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	if (!/^[0-9a-f-]{36}$/i.test(ctx.params.id)) error(404, 'Not found');
	try {
		return { s: await mine<SampleT>(ctx, `/v1/samples/${ctx.params.id}`) };
	} catch (e) {
		if (e instanceof ApiError && e.status === 404) error(404, 'This sample request was not found.');
		throw e;
	}
};
