import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

// Module 1 has no public home page yet.
export const load: PageServerLoad = ({ locals }) => {
	redirect(303, locals.signedIn ? '/account/profile' : '/login');
};
