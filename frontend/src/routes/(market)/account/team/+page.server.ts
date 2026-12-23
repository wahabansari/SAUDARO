import type { PageServerLoad } from './$types';
import { mine } from '$lib/server/guard';
import type { InvitationT, MemberT } from '$lib/account/types';

export const load: PageServerLoad = async (ctx) => {
	const [members, invitations] = await Promise.all([
		mine<MemberT[]>(ctx, '/v1/company/members').catch(() => [] as MemberT[]),
		mine<InvitationT[]>(ctx, '/v1/company/invitations').catch(() => [] as InvitationT[])
	]);
	return { members, invitations };
};
