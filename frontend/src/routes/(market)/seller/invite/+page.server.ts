import type { PageServerLoad } from './$types';
import { requireSignedIn, mine } from '$lib/server/guard';
import { privatePage } from '$lib/server/orders';
import { readOr } from '$lib/server/m5';
import type { ClaimRow, InvitationRow, ReferralData } from '$lib/m5/types';

export const load: PageServerLoad = async (ctx) => {
	requireSignedIn(ctx);
	privatePage(ctx);
	const [ref, inv, claims, text] = await Promise.all([
		mine<ReferralData>(ctx, '/v1/referral'),
		readOr<{ items: InvitationRow[] }>(ctx, '/v1/referral/invitations', { items: [] }),
		readOr<{ items: ClaimRow[] }>(ctx, '/v1/history-claims', { items: [] }),
		readOr<{ text: string }>(ctx, '/v1/referral/share-text', { text: '' })
	]);
	return { ref, invitations: inv.items, claims: claims.items, shareText: text.text };
};
