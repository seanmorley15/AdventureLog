import { describe, expect, it } from 'vitest';
import { isPasswordResetSuccess } from './allauth-password-reset';

const answer = (status: number) => new Response(null, { status });

describe('isPasswordResetSuccess', () => {
	it('takes the 401 allauth sends after changing the password as a success', () => {
		const body = {
			status: 401,
			data: { flows: [{ id: 'login' }, { id: 'signup' }] },
			meta: { is_authenticated: false }
		};
		expect(isPasswordResetSuccess(answer(401), body)).toBe(true);
	});

	it('takes a link that does not work, and an answer without a body, as a failure', () => {
		const body = { status: 400, errors: [{ code: 'invalid_password_reset', param: 'key' }] };
		expect(isPasswordResetSuccess(answer(400), body)).toBe(false);
		expect(isPasswordResetSuccess(answer(401), null)).toBe(false);
	});
});
