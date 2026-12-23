import type { PageServerLoad } from './$types';
import { error } from '@sveltejs/kit';
import { requireSignedIn } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import { isId, readOr, readOr404 } from '$lib/server/m5';
import type { ImportJob, ImportRow } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const id = ctx.url.searchParams.get('job');
	if (id && !isId(id)) error(404, 'Not found');
	const filter = ctx.url.searchParams.get('rows') === 'errors' ? 'error' : '';
	const jobs = await readOr<{ items: ImportJob[] }>(ctx, '/v1/product-imports', { items: [] });
	if (!id) return { jobs: jobs.items, job: null, rows: [] as ImportRow[], filter };
	const job = await readOr404<ImportJob>(ctx, `/v1/product-imports/${id}`);
	const rows = await readOr<{ items: ImportRow[]; next_after: number | null }>(ctx, `/v1/product-imports/${id}/rows?limit=100${filter ? `&status=${filter}` : ''}`, { items: [], next_after: null });
	return { jobs: jobs.items, job, rows: rows.items, filter, more: rows.next_after !== null };
};
