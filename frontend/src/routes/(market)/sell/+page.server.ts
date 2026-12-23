import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { ProductRow, VerificationT, CertT } from '$lib/sell/types';

export const load: PageServerLoad = async (ctx) => {
	const parent = await ctx.parent();
	if (!parent.isSeller || !parent.store?.exists) return { products: [] as ProductRow[], certs: [] as CertT[], verification: null as VerificationT | null, views: 0 };
	const [products, certs, verification, stats] = await Promise.all([
		mine<{ items: ProductRow[] }>(ctx, '/v1/store/products?limit=100').catch(() => ({ items: [] as ProductRow[] })),
		mine<CertT[]>(ctx, '/v1/store/certificates').catch(() => [] as CertT[]),
		mine<VerificationT>(ctx, '/v1/store/verification').catch(() => null),
		mine<{ days: Array<{ views: number }> }>(ctx, '/v1/store/stats').catch(() => ({ days: [] }))
	]);
	return { products: products.items, certs, verification, views: stats.days.reduce((a, d) => a + d.views, 0) };
};
