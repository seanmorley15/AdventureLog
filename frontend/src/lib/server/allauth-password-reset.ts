/**
 * Whether allauth changed the password. It answers 401 when it did, because the person is not
 * logged in by it; a link that does not work, or a refused password, is a 400.
 */
export function isPasswordResetSuccess(response: Response, body: unknown): boolean {
	if (response.status === 200) return true;
	const meta = (body as { meta?: { is_authenticated?: boolean } } | null)?.meta;
	return response.status === 401 && meta?.is_authenticated === false;
}
