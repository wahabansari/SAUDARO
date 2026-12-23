import type { LayoutServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { CategoryNode } from '$lib/market/types';

export const load: LayoutServerLoad = async (ctx) => {
	const [categories, fx] = await Promise.all([
		soft<CategoryNode[]>(ctx, '/v1/categories'),
		soft<{ rates: Record<string, string | number> }>(ctx, '/v1/fx-rates')
	]);
	const rates: Record<string, number> = {};
	for (const [k, v] of Object.entries(fx?.rates ?? {})) if (Number.isFinite(Number(v))) rates[k] = Number(v);
	return {
		signedIn: ctx.locals.signedIn,
		categories: categories ?? [],
		rates,
		currency: /^[A-Z]{3}$/.test(ctx.cookies.get('sd_cur') ?? '') ? ctx.cookies.get('sd_cur')! : 'USD'
	};
};
