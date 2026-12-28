import { describe, expect, it } from 'vitest';
import { isPlainFormPost } from './django-proxy';

// GHSA-vr7m-q5hr-xx4c
describe('isPlainFormPost', () => {
	const send = (type: string, session: string | undefined = 'abc') =>
		isPlainFormPost(
			new Request('http://localhost/api/x/', {
				method: 'POST',
				headers: { 'content-type': type },
				body: 'x'
			}),
			session
		);

	it('refuses what a plain form can send with a session', () => {
		expect(send('text/plain')).toBe(true);
		expect(send('Text/Plain; charset=UTF-8')).toBe(true);
		expect(send('application/x-www-form-urlencoded')).toBe(true);
	});

	it('lets through what the app and API clients send', () => {
		expect(send('application/json')).toBe(false);
		expect(send('multipart/form-data; boundary=x')).toBe(false);
		expect(send('application/x-www-form-urlencoded', '')).toBe(false);
		expect(
			isPlainFormPost(new Request('http://localhost/api/x/', { method: 'DELETE' }), 'abc')
		).toBe(false);
	});
});
