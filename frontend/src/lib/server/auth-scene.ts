import type { Cookies } from '@sveltejs/kit';
import { BACKGROUND_COOKIE, getRandomBackground, getRandomQuote } from '#lib';

/** The photo and quote around the sign-in card. */
export function authScene(cookies: Cookies) {
	return {
		quote: getRandomQuote(),
		background: getRandomBackground(cookies.get(BACKGROUND_COOKIE))
	};
}

export type AuthScene = ReturnType<typeof authScene>;
