import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import {
	addToast,
	holdToasts,
	releaseToasts,
	removeToast,
	runToastAction,
	toasts
} from './toasts.js';

beforeEach(() => {
	vi.useFakeTimers();
	toasts.set([]);
});
afterEach(() => vi.useRealTimers());

describe('toasts', () => {
	it('gives two toasts added in the same millisecond distinct ids', () => {
		vi.setSystemTime(1_000);
		addToast('info', 'a');
		addToast('info', 'b');
		const [a, b] = get(toasts);
		expect(a.id).not.toBe(b.id);
		removeToast(a.id);
		expect(get(toasts).map((t) => t.message)).toEqual(['b']);
	});

	it('keeps a toast up for five seconds, or eight when it carries an action', () => {
		addToast('info', 'a');
		expect(get(toasts)[0].duration).toBe(5000);
		vi.advanceTimersByTime(5000);
		expect(get(toasts)).toHaveLength(0);
		addToast('info', 'b', undefined, { label: 'Undo', run: () => {} });
		expect(get(toasts)[0].duration).toBe(8000);
		vi.advanceTimersByTime(7999);
		expect(get(toasts)).toHaveLength(1);
		vi.advanceTimersByTime(1);
		expect(get(toasts)).toHaveLength(0);
	});

	it('calls onExpire once when an action toast times out or is closed', () => {
		const onExpire = vi.fn();
		addToast('info', 'a', undefined, { label: 'Undo', run: () => {}, onExpire });
		vi.advanceTimersByTime(8000);
		expect(onExpire).toHaveBeenCalledTimes(1);

		const closed = vi.fn();
		const id = addToast('info', 'b', undefined, { label: 'Undo', run: () => {}, onExpire: closed });
		removeToast(id);
		expect(closed).toHaveBeenCalledTimes(1);
		vi.advanceTimersByTime(8000);
		expect(closed).toHaveBeenCalledTimes(1);
	});

	it('runs the action and never calls onExpire after it', async () => {
		const run = vi.fn();
		const onExpire = vi.fn();
		const id = addToast('info', 'a', undefined, { label: 'Undo', run, onExpire });
		await runToastAction(id);
		expect(run).toHaveBeenCalledTimes(1);
		expect(get(toasts)).toHaveLength(0);
		removeToast(id);
		vi.advanceTimersByTime(8000);
		expect(onExpire).not.toHaveBeenCalled();
	});

	it('keeps the same message up longer instead of showing it twice', () => {
		addToast('error', 'Offline');
		vi.advanceTimersByTime(7000);
		addToast('error', 'Offline');
		expect(get(toasts)).toHaveLength(1);
		vi.advanceTimersByTime(7000);
		expect(get(toasts)).toHaveLength(1);
		vi.advanceTimersByTime(1000);
		expect(get(toasts)).toHaveLength(0);
	});

	it('shows three at most, and never pushes out one that offers Undo', () => {
		addToast('info', 'undo me', undefined, { label: 'Undo', run: () => {} });
		for (const message of ['a', 'b', 'c']) addToast('info', message);
		expect(get(toasts).map((t) => t.message)).toEqual(['undo me', 'b', 'c']);
	});

	it('waits while someone points at them', () => {
		addToast('info', 'a');
		holdToasts();
		vi.advanceTimersByTime(60_000);
		expect(get(toasts)).toHaveLength(1);
		releaseToasts();
		vi.advanceTimersByTime(3000);
		expect(get(toasts)).toHaveLength(0);
	});
});
