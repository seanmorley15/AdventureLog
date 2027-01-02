import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import { deferredDelete, hideFromList } from './deferred-delete.js';
import { runToastAction, toasts } from './toasts.js';

type Item = { id: string };

function setup(status = 204) {
	let list: Item[] = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
	const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) => ({ status }));
	vi.stubGlobal('fetch', fetchMock);
	const onDeleted = vi.fn();
	const deletes = deferredDelete<Item>({
		url: (item) => `/api/things/${item.id}/`,
		hide: (item) =>
			hideFromList(
				item,
				() => list,
				(next) => (list = next)
			),
		onDeleted,
		message: () => 'Removed',
		undoLabel: () => 'Undo',
		failedMessage: () => 'Failed'
	});
	return { deletes, fetchMock, onDeleted, ids: () => list.map((item) => item.id) };
}

beforeEach(() => {
	vi.useFakeTimers();
	toasts.set([]);
	vi.spyOn(console, 'error').mockImplementation(() => {});
});
afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

describe('deferredDelete', () => {
	it('hides at once and sends the DELETE only when the Undo toast expires', async () => {
		const { deletes, fetchMock, onDeleted, ids } = setup();
		deletes.remove({ id: 'b' });
		expect(ids()).toEqual(['a', 'c']);
		expect(fetchMock).not.toHaveBeenCalled();
		await vi.advanceTimersByTimeAsync(8000);
		expect(fetchMock).toHaveBeenCalledTimes(1);
		expect(fetchMock.mock.calls[0][0]).toBe('/api/things/b/');
		expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: 'DELETE', keepalive: true });
		expect(onDeleted).toHaveBeenCalledWith({ id: 'b' });
		expect(ids()).toEqual(['a', 'c']);
	});

	it('Undo puts it back where it was and never sends the DELETE', async () => {
		const { deletes, fetchMock, ids } = setup();
		deletes.remove({ id: 'b' });
		await runToastAction(get(toasts)[0].id);
		expect(ids()).toEqual(['a', 'b', 'c']);
		await vi.advanceTimersByTimeAsync(8000);
		deletes.flush();
		expect(fetchMock).not.toHaveBeenCalled();
	});

	it('flush sends held-back DELETEs once, and the later timeout sends nothing more', async () => {
		const { deletes, fetchMock } = setup();
		deletes.remove({ id: 'a' });
		deletes.remove({ id: 'c' });
		deletes.flush();
		await vi.advanceTimersByTimeAsync(8000);
		expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
			'/api/things/a/',
			'/api/things/c/'
		]);
		expect(get(toasts)).toHaveLength(0);
	});

	it('puts the item back and says so when the DELETE fails', async () => {
		const { deletes, onDeleted, ids } = setup(500);
		deletes.remove({ id: 'b' });
		deletes.flush();
		await vi.waitFor(() => expect(ids()).toEqual(['a', 'b', 'c']));
		expect(onDeleted).not.toHaveBeenCalled();
		expect(get(toasts).map((toast) => [toast.type, toast.message])).toEqual([['error', 'Failed']]);
	});
});

describe('deferredDelete isHidden', () => {
	it('stays true until the DELETE settles, for every caller, and clears on Undo', async () => {
		let resolve: (value: { status: number }) => void = () => {};
		vi.stubGlobal(
			'fetch',
			vi.fn(() => new Promise<{ status: number }>((r) => (resolve = r)))
		);
		const options = {
			url: (item: Item) => `/api/things/${item.id}/`,
			hide: () => () => {},
			message: () => 'Removed',
			undoLabel: () => 'Undo',
			failedMessage: () => 'Failed'
		};
		const mine = deferredDelete<Item>(options);
		const other = deferredDelete<Item>(options);

		mine.remove({ id: 'x' });
		expect(mine.isHidden('x')).toBe(true);
		expect(other.isHidden('x')).toBe(true);
		mine.flush(); // DELETE in flight
		expect(other.isHidden('x')).toBe(true);
		resolve({ status: 204 });
		await vi.waitFor(() => expect(other.isHidden('x')).toBe(false));

		mine.remove({ id: 'y' });
		await runToastAction(get(toasts)[0].id);
		expect(mine.isHidden('y')).toBe(false);
	});
});
