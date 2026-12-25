import type { LayoutServerLoad } from './$types';
import { soft } from '$lib/server/market';
import type { CategoryNode } from '$lib/market/types';
import { siteConfig } from '$lib/server/m6';
import { mine } from '$lib/server/guard';
import type { MeT } from '$lib/account/types';

export const load: LayoutServerLoad = async (ctx) => {
	const [categories, fx, site, me] = await Promise.all([
		soft<CategoryNode[]>(ctx, '/v1/categories'),
		soft<{ rates: Record<string, string | number> }>(ctx, '/v1/fx-rates'),
		siteConfig(ctx.locals.requestId),
		ctx.locals.signedIn ? mine<MeT>(ctx, '/v1/me').catch(() => null) : Promise.resolve(null)
	]);
	const rates: Record<string, number> = {};
	for (const [k, v] of Object.entries(fx?.rates ?? {})) if (Number.isFinite(Number(v))) rates[k] = Number(v);
	return {
		signedIn: ctx.locals.signedIn,
		who: me ? { name: me.profile.full_name, company: me.company?.legal_name ?? null, avatar: me.profile.avatar_url } : null,
		site,
		categories: categories ?? [],
		rates,
		currency: /^[A-Z]{3}$/.test(ctx.cookies.get('sd_cur') ?? '') ? ctx.cookies.get('sd_cur')! : 'USD'
	};
};
