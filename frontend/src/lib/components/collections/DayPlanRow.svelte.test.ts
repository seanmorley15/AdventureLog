import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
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
		await page.getByRole('button', { name: 'Log visit' }).click();
		const [mia, sam] = [page.getByRole('checkbox').first(), page.getByRole('checkbox').nth(1)];
		await expect.element(mia).toBeChecked();
		await expect.element(sam).toBeChecked();
		await mia.click();
		await page.getByRole('button', { name: 'Log', exact: true }).click();
		expect(onLogVisit).toHaveBeenCalledWith(expect.anything(), undefined, ['sam']);
	});

	it('pre-checks only you on a trip of five or more', async () => {
		setup(undefined, [
			...collaborators,
			{ uuid: 'a', username: 'ana', first_name: 'Ana', last_name: null },
			{ uuid: 'b', username: 'ben', first_name: 'Ben', last_name: null },
			{ uuid: 'c', username: 'cy', first_name: 'Cy', last_name: null }
		]);
		await page.getByRole('button', { name: 'Log visit' }).click();
		const boxes = page.getByRole('checkbox');
		await expect.element(boxes.first()).toBeChecked();
		for (let index = 1; index < 5; index++) {
			await expect.element(boxes.nth(index)).not.toBeChecked();
		}
		// Select all / none is still there.
		await page.getByRole('button', { name: en.visits.select_all }).click();
		await expect.element(boxes.nth(4)).toBeChecked();
	});

	it('asks the first time, then logs in one tap with the same people, offering Change', async () => {
		const onLogVisit = setup();
		await page.getByRole('button', { name: 'Log visit' }).click();
		await page.getByRole('checkbox').first().click();
		await page.getByRole('button', { name: 'Log', exact: true }).click();
		expect(onLogVisit).toHaveBeenCalledWith(expect.anything(), undefined, ['sam']);
		document.body.innerHTML = '';

		const again = setup();
		await expectWith('With Sam Roe');
		await page.getByRole('button', { name: 'Log visit' }).click();
		expect(again).toHaveBeenCalledWith(expect.anything(), undefined, ['sam']);
		await expect.element(page.getByRole('dialog')).not.toBeInTheDocument();
	});

	it('reopens the picker from Change, starting from the remembered people', async () => {
		localStorage.setItem('trip-travelers:v3:me:c1', JSON.stringify(['me']));
		const onLogVisit = setup();
		await expectWith('With you');
		await page.getByRole('button', { name: en.itinerary.change_who_went }).click();
		const [mia, sam] = [page.getByRole('checkbox').first(), page.getByRole('checkbox').nth(1)];
		await expect.element(mia).toBeChecked();
		await expect.element(sam).not.toBeChecked();
		await sam.click();
		await page.getByRole('button', { name: 'Log', exact: true }).click();
		expect(onLogVisit).toHaveBeenCalledWith(expect.anything(), undefined, ['me', 'sam']);
	});

	it('still asks for the people when it must ask for a date', async () => {
		localStorage.setItem('trip-travelers:v3:me:c1', JSON.stringify(['sam']));
		const onLogVisit = setup(undefined, collaborators, false);
		await page.getByRole('button', { name: 'Log visit' }).click();
		await expect.element(page.getByRole('dialog')).toBeVisible();
		await expect.element(page.getByRole('checkbox').nth(1)).toBeChecked();
		await expect.element(page.getByRole('checkbox').first()).not.toBeChecked();
		expect(onLogVisit).not.toHaveBeenCalled();
	});

	it('disables Log while nobody is checked and never sends an empty list', async () => {
		const onLogVisit = setup();
		await page.getByRole('button', { name: 'Log visit' }).click();
		await page.getByRole('checkbox').first().click();
		await page.getByRole('checkbox').nth(1).click();
		await expect.element(page.getByRole('alert')).toHaveTextContent('Pick at least one person');
		const log = page.getByRole('button', { name: 'Log', exact: true });
		await expect.element(log).toBeDisabled();
		expect(onLogVisit).not.toHaveBeenCalled();
	});
});

describe('DayPlanRow "Who went with you?" popover', () => {
	beforeEach(() => {
		localStorage.clear();
	});

	it('is a labelled dialog the trigger controls, taking focus in and giving it back', async () => {
		setup();
		const trigger = page.getByRole('button', { name: 'Log visit' });
		await expect.element(trigger).toHaveAttribute('aria-expanded', 'false');
		await trigger.click();
		const popover = page.getByRole('dialog', { name: en.itinerary.who_went });
		await expect.element(popover).toBeVisible();
		await expect.element(trigger).toHaveAttribute('aria-expanded', 'true');
		const popoverEl = await popover.element();
		expect((await trigger.element()).getAttribute('aria-controls')).toBe(popoverEl.id);
		await vi.waitFor(() => expect(popoverEl.contains(document.activeElement)).toBe(true));
		await userEvent.keyboard('{Escape}');
		await expect.element(popover).not.toBeInTheDocument();
		await vi.waitFor(() => expect(document.activeElement).toBe(trigger.element()));
	});
});

describe('DayPlanRow visited stop', () => {
	it('names who was there to screen readers', async () => {
		const visit = {
			id: 'v1',
			start_date: '2026-06-01',
			end_date: '2026-06-01',
			travelers: collaborators
		};
		const row: any = {
			id: 'row1',
			item: { id: 'row1', object_id: 'loc1', day_index: 1, logged_visit: 'v1', is_optional: false },
			type: 'location',
			objectId: 'loc1',
			object: { id: 'loc1', name: 'Hut', visits: [visit] }
		};
		render(DayPlanRow as any, {
			row,
			canModify: true,
			dateFormat: '24h',
			hasProjectedDate: true,
			collection: { id: 'c1', collaborators, itinerary: [row.item], locations: [row.object] },
			currentUserUuid: 'me'
		});
		await expect
			.element(page.getByRole('img', { name: `${en.itinerary.went_with}: Mia Lee, Sam Roe` }))
			.toBeVisible();
	});
});

function loggedRow(travelers: typeof collaborators, start = '2026-06-01') {
	const visit = { id: 'v1', start_date: start, end_date: start, travelers };
	const row: any = {
		id: 'row1',
		item: { id: 'row1', object_id: 'loc1', day_index: 1, logged_visit: 'v1', is_optional: false },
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

describe('DayPlanRow Visited or Logged', () => {
	it('says Visited, in green, when you were on a visit that has started', async () => {
		render(DayPlanRow as any, loggedRow(collaborators));
		const badge = page.getByRole('link', { name: en.itinerary.visited });
		await expect.element(badge).toBeVisible();
		await expect.element(badge).toHaveClass(/badge-success/);
	});

	it("says Logged, not Visited, on someone else's visit", async () => {
		render(DayPlanRow as any, loggedRow([collaborators[1]]));
		const badge = page.getByRole('link', { name: en.itinerary.logged, exact: true });
		await expect.element(badge).toBeVisible();
		await expect.element(badge).not.toHaveClass(/badge-success/);
		expect(page.getByRole('link', { name: en.itinerary.visited }).elements()).toHaveLength(0);
	});

	it('says Logged while your visit is still to come', async () => {
		render(DayPlanRow as any, loggedRow(collaborators, '2999-01-01'));
		await expect
			.element(page.getByRole('link', { name: en.itinerary.logged, exact: true }))
			.toBeVisible();
	});
});

describe("DayPlanRow I wasn't there", () => {
	it('takes you off a logged stop you are on, without asking when others stay on it', async () => {
		const onLeaveVisit = vi.fn(async () => true);
		render(DayPlanRow as any, { ...loggedRow(collaborators), onLeaveVisit });
		await page.getByRole('button', { name: en.visits.i_wasnt_there }).click();
		expect(onLeaveVisit).toHaveBeenCalledWith('v1');
		expect(page.getByRole('dialog').elements()).toHaveLength(0);
	});

	it('is not offered on a visit you are not on, which offers I was there too', async () => {
		render(DayPlanRow as any, {
			...loggedRow([collaborators[1]]),
			onLeaveVisit: vi.fn(),
			onJoinVisit: vi.fn()
		});
		await expect
			.element(page.getByRole('button', { name: en.itinerary.was_there_too }))
			.toBeVisible();
		expect(page.getByRole('button', { name: en.visits.i_wasnt_there }).elements()).toHaveLength(0);
	});

	it('asks first when you are the only one on the visit, since leaving deletes it', async () => {
		const onLeaveVisit = vi.fn(async () => true);
		render(DayPlanRow as any, { ...loggedRow([collaborators[0]]), onLeaveVisit });
		await page.getByRole('button', { name: en.visits.i_wasnt_there }).click();
		const dialog = page.getByRole('dialog', { name: en.visits.delete_visit_title });
		await expect.element(dialog.getByText(en.visits.last_traveler_warning)).toBeVisible();
		expect(onLeaveVisit).not.toHaveBeenCalled();
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await vi.waitFor(() => expect(onLeaveVisit).toHaveBeenCalledWith('v1'));
	});

	it('keeps you on the visit when that confirm is cancelled', async () => {
		const onLeaveVisit = vi.fn(async () => true);
		render(DayPlanRow as any, { ...loggedRow([collaborators[0]]), onLeaveVisit });
		await page.getByRole('button', { name: en.visits.i_wasnt_there }).click();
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
		await page.getByRole('button', { name: 'Log visit' }).click();
		const [mia, sam] = [page.getByRole('checkbox').first(), page.getByRole('checkbox').nth(1)];
		await mia.click();
		await page.getByRole('button', { name: 'Log', exact: true }).click();
		await expect.element(page.getByLabelText(en.itinerary.visit_date)).toBeVisible();
		await expect.element(mia).not.toBeChecked();
		await expect.element(sam).toBeChecked();
		await page.getByRole('button', { name: 'Log', exact: true }).click();
		expect(onLogVisit).toHaveBeenLastCalledWith(expect.anything(), expect.any(String), ['sam']);
	});
});

describe('DayPlanRow Log visit default date', () => {
	beforeEach(() => {
		localStorage.clear();
	});

	it("defaults the date to the trip's local day, not the device's", async () => {
		vi.useFakeTimers({ toFake: ['Date'] });
		vi.setSystemTime(new Date('2026-03-01T20:00:00Z'));
		try {
			const row: any = {
				id: 'row1',
				item: { id: 'row1', day_index: null, logged_visit: null, is_optional: false },
				type: 'location',
				objectId: 'loc1',
				object: { id: 'loc1', name: 'Hut', visits: [] }
			};
			render(DayPlanRow as any, {
				row,
				canModify: true,
				dateFormat: '24h',
				hasProjectedDate: false,
				collection: {
					id: 'c1',
					timezone: 'Pacific/Auckland',
					collaborators,
					itinerary: [row.item],
					locations: [row.object]
				},
				currentUserUuid: 'me',
				onLogVisit: vi.fn(async () => 'ok' as const)
			});
			await page.getByRole('button', { name: 'Log visit' }).click();
			await expect.element(page.getByLabelText(en.itinerary.visit_date)).toHaveValue('2026-03-02');
		} finally {
			vi.useRealTimers();
		}
	});
});

describe('DayPlanRow Remove from collection', () => {
	function menu(
		currentUserUuid: string,
		role: string,
		removingFromCollection: string | null = null
	) {
		const row: any = {
			id: 'row1',
			item: { id: 'row1', day_index: 1, span_end_index: 1, logged_visit: null, is_optional: false },
			type: 'location',
			objectId: 'loc1',
			object: {
				id: 'loc1',
				name: 'Hut',
				visits: [],
				user: { uuid: 'owner' },
				created_by_you: true
			}
		};
		render(DayPlanRow as any, {
			row,
			canModify: true,
			dateFormat: '24h',
			hasProjectedDate: true,
			collection: {
				id: 'c1',
				user: 'owner',
				collaborators: [{ uuid: 'me', username: 'me', is_owner: false, role }],
				itinerary: [row.item],
				locations: [row.object]
			},
			currentUserUuid,
			removingFromCollection
		});
	}

	it('spins and waits while its removal is checked, and waits for another row', async () => {
		menu('me', 'editor', 'this');
		const item = page.getByRole('menuitem', { name: 'Remove from Collection' });
		await expect.element(item).toBeDisabled();
		await expect.element(item).toHaveAttribute('aria-busy', 'true');
	});

	it('waits, without spinning, while another row is being removed', async () => {
		menu('me', 'editor', 'other');
		const item = page.getByRole('menuitem', { name: 'Remove from Collection' });
		await expect.element(item).toBeDisabled();
		await expect.element(item).toHaveAttribute('aria-busy', 'false');
	});

	it('is offered to an editor who added the place', async () => {
		menu('me', 'editor');
		await expect
			.element(page.getByRole('menuitem', { name: 'Remove from Collection' }))
			.toBeInTheDocument();
	});

	it('is not offered once that person is a viewer', async () => {
		menu('me', 'viewer');
		await expect
			.element(page.getByRole('menuitem', { name: 'Remove from Collection' }))
			.not.toBeInTheDocument();
	});
});

describe('DayPlanRow on a phone', () => {
	beforeEach(() => {
		localStorage.clear();
	});

	it('offers one way to close the Log visit popover', async () => {
		setup();
		await page.getByRole('button', { name: 'Log visit' }).click();
		const popover = page.getByRole('dialog', { name: en.itinerary.who_went });
		await expect.element(popover).toBeVisible();
		expect(popover.getByRole('button', { name: en.about.close }).elements()).toHaveLength(1);
	});

	it('wraps the visit status under the name and keeps two avatars, then +N', async () => {
		const kim = { uuid: 'kim', username: 'kim', first_name: 'Kim', last_name: 'Ng' };
		const props = loggedRow([...collaborators, kim]);
		props.collection.collaborators = [...collaborators, kim];
		render(DayPlanRow as any, props);
		const status = page.getByRole('link', { name: en.itinerary.visited });
		await expect.element(status).toBeVisible();
		const group = (await status.element()).parentElement!;
		expect(group.className).toMatch(/max-sm:order-last/);
		expect(group.className).toMatch(/max-sm:w-full/);
		const avatars = page.getByRole('img', { name: /Who was there/ });
		const more = (await avatars.element()).querySelector('[aria-hidden="true"]');
		expect(more?.textContent?.trim()).toBe('+1');
		expect(more?.className).toMatch(/sm:hidden/);
		const third = (await avatars.element()).querySelector('[title="Kim Ng"]');
		expect(third?.className).toMatch(/max-sm:hidden/);
	});
});

describe('DayPlanRow Delete location', () => {
	function menu(canDelete: boolean, onDeleteLocation = vi.fn()) {
		const row: any = {
			id: 'row1',
			item: { id: 'row1', day_index: 1, span_end_index: 1, logged_visit: null, is_optional: false },
			type: 'location',
			objectId: 'loc1',
			object: {
				id: 'loc1',
				name: 'Hut',
				visits: [],
				user: { uuid: 'owner' },
				created_by_you: true,
				can_delete: canDelete
			}
		};
		render(DayPlanRow as any, {
			row,
			canModify: true,
			dateFormat: '24h',
			hasProjectedDate: true,
			collection: {
				id: 'c1',
				user: 'owner',
				collaborators: [{ uuid: 'me', username: 'me', is_owner: false, role: 'editor' }],
				itinerary: [row.item],
				locations: [row.object]
			},
			currentUserUuid: 'me',
			onDeleteLocation
		});
		return onDeleteLocation;
	}

	it('is offered next to Remove from trip for a location you may delete', async () => {
		const onDeleteLocation = menu(true);
		await page.getByRole('button', { name: en.itinerary.item_actions }).click();
		await expect
			.element(page.getByRole('menuitem', { name: en.adventures.remove_from_collection }))
			.toBeInTheDocument();
		await page.getByRole('menuitem', { name: en.adventures.delete_location_short }).click();
		expect(onDeleteLocation).toHaveBeenCalledOnce();
	});

	it('is not offered when you may not delete it', async () => {
		menu(false);
		await page.getByRole('button', { name: en.itinerary.item_actions }).click();
		await expect
			.element(page.getByRole('menuitem', { name: en.adventures.remove_from_collection }))
			.toBeInTheDocument();
		expect(
			page.getByRole('menuitem', { name: en.adventures.delete_location_short }).elements()
		).toHaveLength(0);
	});
});
