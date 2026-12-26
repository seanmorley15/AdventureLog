import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import DayFileRows from './DayFileRows.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const collaborators = [
	{ uuid: 'me', username: 'me', first_name: 'Mia', last_name: 'Lee' },
	{ uuid: 'sam', username: 'sam', first_name: 'Sam', last_name: 'Roe' }
];

function setup(people: any[], timezone?: string, anchored = true) {
	const fetchMock = vi.fn(async () => ({
		ok: true,
		json: async () => ({ activity: { id: 'a1', name: 'Hike', day: 'd1' }, created: false })
	}));
	vi.stubGlobal('fetch', fetchMock);
	render(DayFileRows as any, {
		collection: {
			id: 'c1',
			timezone,
			collaborators: people,
			day_trails: [],
			day_images: [],
			day_activities: [{ id: 'a1', name: 'Hike', sport_type: 'hiking', day: 'd1' }]
		},
		day: { id: 'd1', index: 1 },
		canModify: true,
		anchored,
		currentUserUuid: 'me'
	});
	return fetchMock;
}

describe('DayFileRows Log visit', () => {
	beforeEach(() => {
		localStorage.clear();
	});

	it('asks who was there and logs the checked people', async () => {
		const fetchMock = setup(collaborators);
		await userEvent.click(page.getByRole('button', { name: en.itinerary.log_visit }));
		await expect.element(page.getByText(en.visits.who_was_there)).toBeVisible();
		await userEvent.click(page.getByRole('checkbox', { name: /Sam/ }));
		await userEvent.click(page.getByRole('button', { name: en.itinerary.log, exact: true }));
		await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
		const [url, init] = fetchMock.mock.calls[0] as unknown as [string, { body: string }];
		expect(url).toBe('/api/activities/a1/log-visit/');
		expect(JSON.parse(init.body).traveler_uuids).toEqual(['me']);
	});

	it('logs straight away when nobody else is on the trip', async () => {
		const fetchMock = setup([collaborators[0]]);
		await userEvent.click(page.getByRole('button', { name: en.itinerary.log_visit }));
		await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
		const [, init] = fetchMock.mock.calls[0] as unknown as [string, { body: string }];
		expect(JSON.parse(init.body)).not.toHaveProperty('traveler_uuids');
	});

	it("defaults the visit date to the trip's local day, not UTC or the device's", async () => {
		vi.useFakeTimers({ toFake: ['Date'] });
		vi.setSystemTime(new Date('2026-03-01T20:00:00Z'));
		try {
			// An undated trip asks which date to log.
			setup([collaborators[0]], 'Pacific/Auckland', false);
			await userEvent.click(page.getByRole('button', { name: en.itinerary.log_visit }));
			await expect.element(page.getByLabelText(en.itinerary.visit_date)).toHaveValue('Mar 2, 2026');
		} finally {
			vi.useRealTimers();
		}
	});
});
