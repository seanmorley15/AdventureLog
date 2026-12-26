import { authScene } from '#lib/server/auth-scene.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = ({ cookies }) => ({ scene: authScene(cookies) });
