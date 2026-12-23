import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

// Invitations live on the collections page now.
export const GET: RequestHandler = async () => {
	throw redirect(302, '/collections?view=invites');
};
