import { beforeEach, describe, expect, it, vi } from 'vitest';

const djangoSessionFetch = vi.fn();
const setSessionFromResponse = vi.fn();
vi.mock('#lib/index.server.js', () => ({ djangoSessionFetch }));
vi.mock('#lib/server/session-cookies.js', () => ({ setSessionFromResponse }));

const { prepareInviteSignup } = await import('./invite-signup');
const event = {} as Parameters<typeof prepareInviteSignup>[0];

function answer(body: unknown, status = 200) {
	djangoSessionFetch.mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

beforeEach(() => vi.clearAllMocks());

describe('prepareInviteSignup', () => {
	it('accepts a valid invitation and keeps its session', async () => {
		answer({ valid: true, email: 'ann@example.com' });
		expect(await prepareInviteSignup(event, 'key')).toEqual({
			valid: true,
			email: 'ann@example.com'
		});
		expect(setSessionFromResponse).toHaveBeenCalledOnce();
	});

	it.each([
		['unknown', { valid: false, message: 'invalid' }],
		['expired', { valid: false, expired: true }],
		['accepted', { valid: false, accepted: true }],
		['registered', { valid: false, registered: true }]
	])('passes on why an %s invitation cannot be used, though the answer is 200', async (_, body) => {
		answer(body);
		expect(await prepareInviteSignup(event, 'key')).toMatchObject(body);
		expect(setSessionFromResponse).not.toHaveBeenCalled();
	});

	it('is invalid when the server refuses or does not answer in JSON', async () => {
		answer({}, 404);
		expect((await prepareInviteSignup(event, 'key')).valid).toBe(false);
		djangoSessionFetch.mockResolvedValue(new Response('<html>', { status: 502 }));
		expect((await prepareInviteSignup(event, 'key')).valid).toBe(false);
		expect((await prepareInviteSignup(event, '')).valid).toBe(false);
	});
});
