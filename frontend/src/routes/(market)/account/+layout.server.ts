import type { LayoutServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import type { MeT } from '$lib/account/types';

export const load: LayoutServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	ctx.setHeaders({ 'cache-control': 'no-store' });
	const [me, security] = await Promise.all([
		mine<MeT>(ctx, '/v1/me'),
		mine<{ mfa: { enabled: boolean; policy: string } }>(ctx, '/v1/security/overview').catch(() => null)
	]);
	return { me, mfa: security?.mfa ?? null };
};
