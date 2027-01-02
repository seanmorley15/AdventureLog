import { describe, expect, it, vi } from 'vitest';
import { djangoBrowserFetch } from './django-auth';

/** What Django is told about the visitor when a page signs someone in for them. */
async function forwardedFor(address: string, headers: Record<string, string> = {}) {
	const fetch = vi.fn().mockResolvedValue(new Response());
	await djangoBrowserFetch(
		{
			fetch,
			cookies: { get: () => undefined } as never,
			url: new URL('http://localhost/login'),
			request: new Request('http://localhost/login', { headers }),
			getClientAddress: () => address
		},
		'/api/auth/browser/v1/auth/login',
		{ method: 'POST', csrfToken: 'token' }
	);
	return fetch.mock.calls[0][1].headers['X-Forwarded-For'];
}

describe('djangoBrowserFetch', () => {
	it('tells Django which visitor it is for, so sign-in limits count each one apart', async () => {
		expect(await forwardedFor('203.0.113.5')).toBe('203.0.113.5');
		expect(await forwardedFor('127.0.0.1', { 'x-forwarded-for': '198.51.100.7' })).toBe(
			'198.51.100.7'
		);
	});
});
