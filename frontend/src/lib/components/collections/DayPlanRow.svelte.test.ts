import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import DayPlanRow from './DayPlanRow.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const collaborators = [
	{ uuid: 'me', username: 'me', first_name: 'Mia', last_name: 'Lee' },
	{ uuid: 'sam', username: 'sam', first_name: 'Sam', last_name: 'Roe' }
];

function setup(
	onLogVisit: any = vi.fn(async () => 'ok' as const),
	people: any[] = collaborators,
	hasProjectedDate = true
) {
	const row: any = {
		id: 'row1',
		item: { id: 'row1', day_index: 1, span_end_index: 1, logged_visit: null, is_optional: false },
		type: 'location',
		objectId: 'loc1',
		object: { id: 'loc1', name: 'Hut', visits: [] }
	};
	render(DayPlanRow as any, {
		row,
		canModify: true,
		dateFormat: '24h',
		hasProjectedDate,
		collection: {
			id: 'c1',
			collaborators: people,
			itinerary: [row.item],
			locations: [row.object]
		},
		currentUserUuid: 'me',
		onLogVisit
	});
	return onLogVisit;
}

/** The "With {names} · Change" note next to Log visit. */
async function expectWith(text: string) {
	const change = page.getByRole('button', { name: en.itinerary.change_who_went });
	await expect.element(change).toBeVisible();
	expect((await change.element()).parentElement?.textContent).toContain(text);
}

describe('DayPlanRow Log visit', () => {
	beforeEach(() => {
		localStorage.clear();
	});

	it('pre-checks everyone on a small trip and logs exactly the checked people', async () => {
		const onLogVisit = setup();
		await page.getByRole('button', { name: en.itinerary.log_visit }).click();
		const [mia, sam] = [page.getByRole('checkbox').first(), page.getByRole('checkbox').nth(1)];
		await expect.element(mia).toBeChecked();
		await expect.element(sam).toBeChecked();
		await mia.click();
		await page.getByRole('button', { name: en.itinerary.log, exact: true }).click();
		expect(onLogVisit).toHaveBeenCalledWith(expect.anything(), undefined, ['sam']);
	});

	it('asks the first time, then logs in one tap with the same people, offering Change', async () => {
		const onLogVisit = setup();
		await page.getByRole('button', { name: en.itinerary.log_visit }).click();
		await page.getByRole('checkbox').first().click();
		await page.getByRole('button', { name: en.itinerary.log, exact: true }).click();
		expect(onLogVisit).toHaveBeenCalledWith(expect.anything(), undefined, ['sam']);
		document.body.innerHTML = '';

		const again = setup();
		await expectWith('With Sam Roe');
		await page.getByRole('button', { name: en.itinerary.log_visit }).click();
		expect(again).toHaveBeenCalledWith(expect.anything(), undefined, ['sam']);
		await expect.element(page.getByRole('dialog')).not.toBeInTheDocument();
	});

	it('disables Log while nobody is checked and never sends an empty list', async () => {
		const onLogVisit = setup();
		await page.getByRole('button', { name: en.itinerary.log_visit }).click();
		await page.getByRole('checkbox').first().click();
		await page.getByRole('checkbox').nth(1).click();
		await expect.element(page.getByRole('alert')).toHaveTextContent('Pick at least one person');
		const log = page.getByRole('button', { name: en.itinerary.log, exact: true });
		await expect.element(log).toBeDisabled();
		expect(onLogVisit).not.toHaveBeenCalled();
	});
});

function loggedRow(travelers: typeof collaborators, start = '2026-06-01') {
	// What the server says: you went when you were on it and it has started.
	const you_went = travelers.some((person) => person.uuid === 'me') && start <= '2026-12-11';
	const visit = { id: 'v1', start_date: start, end_date: start, travelers, you_went };
	const row: any = {
		id: 'row1',
		// On the visit's day, so the badge carries no date.
		item: {
			id: 'row1',
			object_id: 'loc1',
			day_index: 1,
			date: start,
			logged_visit: 'v1',
			is_optional: false
		},
		type: 'location',
		objectId: 'loc1',
		object: { id: 'loc1', name: 'Hut', visits: [visit] }
	};
	return {
		row,
		canModify: true,
		dateFormat: '24h',
		hasProjectedDate: true,
		collection: { id: 'c1', collaborators, itinerary: [row.item], locations: [row.object] },
		currentUserUuid: 'me'
	};
}

/** Leaving is in the row's menu, not on the row. */
async function leave() {
	await page.getByRole('button', { name: en.itinerary.item_actions }).click();
	await page.getByRole('button', { name: en.visits.i_wasnt_there }).click();
}

describe("DayPlanRow I wasn't there", () => {
	it('asks first when you are the only one on the visit, since leaving deletes it', async () => {
		const onLeaveVisit = vi.fn(async () => true);
		render(DayPlanRow as any, { ...loggedRow([collaborators[0]]), onLeaveVisit });
		await leave();
		const dialog = page.getByRole('dialog', { name: en.visits.delete_visit_title });
		await expect.element(dialog.getByText(en.visits.last_traveler_warning)).toBeVisible();
		expect(onLeaveVisit).not.toHaveBeenCalled();
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await vi.waitFor(() => expect(onLeaveVisit).toHaveBeenCalledWith('v1'));
	});

	it('keeps you on the visit when that confirm is cancelled', async () => {
		const onLeaveVisit = vi.fn(async () => true);
		render(DayPlanRow as any, { ...loggedRow([collaborators[0]]), onLeaveVisit });
		await leave();
		await page.getByRole('button', { name: en.adventures.cancel, exact: true }).first().click();
		await expect.element(page.getByRole('dialog')).not.toBeInTheDocument();
		expect(onLeaveVisit).not.toHaveBeenCalled();
	});
});

describe('DayPlanRow Log visit when the server asks for a date', () => {
	beforeEach(() => {
		localStorage.clear();
	});

	it('keeps the people just checked when it reopens for the date', async () => {
		const onLogVisit = vi.fn().mockResolvedValueOnce('date_required').mockResolvedValueOnce('ok');
		setup(onLogVisit);
		await page.getByRole('button', { name: en.itinerary.log_visit }).click();
		const [mia, sam] = [page.getByRole('checkbox').first(), page.getByRole('checkbox').nth(1)];
		await mia.click();
		await page.getByRole('button', { name: en.itinerary.log, exact: true }).click();
		await expect.element(page.getByLabelText(en.itinerary.visit_date)).toBeVisible();
		await expect.element(mia).not.toBeChecked();
		await expect.element(sam).toBeChecked();
		await page.getByRole('button', { name: en.itinerary.log, exact: true }).click();
		expect(onLogVisit).toHaveBeenLastCalledWith(expect.anything(), expect.any(String), ['sam']);
	});
});
