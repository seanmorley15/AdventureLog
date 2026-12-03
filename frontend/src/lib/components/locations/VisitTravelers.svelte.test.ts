import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import VisitTravelers from './VisitTravelers.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const me = { uuid: 'me', username: 'me', first_name: 'Mia', last_name: 'Lee' };
const sam = { uuid: 'sam', username: 'sam', first_name: null, last_name: null };
const visit = (travelers?: unknown[]) => ({ id: 'v1', travelers }) as never;

describe('VisitTravelers', () => {
	it('hides the leave button when the user is the only traveler', async () => {
		render(VisitTravelers, { visit: visit([me]), currentUserUuid: 'me' });
		await expect.element(page.getByText('Mia Lee').or(page.getByText('You'))).toBeVisible();
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});

	it('shows "I wasn\'t there" when someone else is on the visit too', async () => {
		render(VisitTravelers, { visit: visit([me, sam]), currentUserUuid: 'me' });
		await expect.element(page.getByRole('button', { name: en.visits.i_wasnt_there })).toBeVisible();
	});

	it('shows "I was there too" to a non-traveler', async () => {
		render(VisitTravelers, { visit: visit([sam]), currentUserUuid: 'me' });
		await expect
			.element(page.getByRole('button', { name: en.visits.i_was_there_too }))
			.toBeVisible();
	});

	it('says who was there in text, not in an aria-label on a plain div', async () => {
		const { container } = await render(VisitTravelers, {
			visit: visit([me, sam]),
			currentUserUuid: 'me'
		});
		await expect.element(page.getByText(en.visits.who_was_there + ':')).toHaveClass('sr-only');
		expect(container.querySelector('div[aria-label]:not([role])')).toBeNull();
	});

	it('renders nothing without a travelers field', async () => {
		render(VisitTravelers, { visit: visit(undefined), currentUserUuid: 'me' });
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});
});

describe('VisitTravelers waiting for your answer', () => {
	afterEach(() => vi.unstubAllGlobals());

	const pendingVisit = (travelers: unknown[]) =>
		({
			id: 'v1',
			needs_confirmation: true,
			travelers: travelers.map((person: any) =>
				person.uuid === 'me' ? { ...person, pending: true } : person
			)
		}) as never;

	function mockConfirm(status = 200) {
		const spy = vi.fn(async (url: string, _init?: RequestInit) =>
			status === 204
				? new Response(null, { status: 204 })
				: new Response(JSON.stringify({ id: 'v1', needs_confirmation: false, travelers: [] }), {
						status,
						headers: { 'Content-Type': 'application/json' }
					})
		);
		vi.stubGlobal('fetch', spy);
		return spy;
	}

	it('asks whether you went, instead of the leave button, and marks you not confirmed', async () => {
		render(VisitTravelers, { visit: pendingVisit([me, sam]), currentUserUuid: 'me' });
		await expect.element(page.getByText(en.visits.did_you_go)).toBeVisible();
		await expect.element(page.getByText(`You (${en.visits.not_confirmed}), sam`)).toBeVisible();
		expect(page.getByRole('button', { name: en.visits.i_wasnt_there }).elements()).toHaveLength(0);
	});

	it('says yes with went: true and hands back the visit', async () => {
		const spy = mockConfirm();
		const onchange = vi.fn();
		render(VisitTravelers, { visit: pendingVisit([me, sam]), currentUserUuid: 'me', onchange });
		await page.getByRole('button', { name: en.notifications.yes_i_went }).click();
		await vi.waitFor(() => expect(onchange).toHaveBeenCalled());
		const [url, init] = spy.mock.calls[0];
		expect(url).toBe('/api/visits/v1/confirm/');
		expect(JSON.parse(String(init?.body))).toEqual({ went: true });
		expect(onchange.mock.calls[0][0]).toMatchObject({ id: 'v1' });
	});

	it('says no straight away when others stay on it', async () => {
		const spy = mockConfirm();
		render(VisitTravelers, { visit: pendingVisit([me, sam]), currentUserUuid: 'me' });
		await page.getByRole('button', { name: en.notifications.answer_no, exact: true }).click();
		await vi.waitFor(() => expect(spy).toHaveBeenCalledOnce());
		expect(JSON.parse(String(spy.mock.calls[0][1]?.body))).toEqual({ went: false });
	});

	it('asks first when no would delete the visit, then reports it gone', async () => {
		const spy = mockConfirm(204);
		const onchange = vi.fn();
		render(VisitTravelers, { visit: pendingVisit([me]), currentUserUuid: 'me', onchange });
		await page.getByRole('button', { name: en.notifications.answer_no, exact: true }).click();
		await expect
			.element(page.getByRole('dialog', { name: en.visits.delete_visit_title }))
			.toBeVisible();
		expect(spy).not.toHaveBeenCalled();
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await vi.waitFor(() => expect(onchange).toHaveBeenCalledWith(null));
	});
});
