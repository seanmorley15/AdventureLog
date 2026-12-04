import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import { addToast, removeToast, toasts } from './toasts.js';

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

	it('keeps the default five seconds without an action', () => {
		addToast('info', 'a');
		expect(get(toasts)[0].duration).toBe(5000);
		vi.advanceTimersByTime(5000);
		expect(get(toasts)).toHaveLength(0);
	});

	it('keeps a toast with an action up for eight seconds', () => {
		addToast('info', 'a', undefined, { label: 'Undo', run: () => {} });
		expect(get(toasts)[0].duration).toBe(8000);
		vi.advanceTimersByTime(7999);
		expect(get(toasts)).toHaveLength(1);
		vi.advanceTimersByTime(1);
		expect(get(toasts)).toHaveLength(0);
	});

	it('stores the action on the toast', () => {
		const run = vi.fn();
		addToast('info', 'a', 3000, { label: 'Undo', run });
		const t = get(toasts)[0];
		expect(t.duration).toBe(3000);
		expect(t.action?.label).toBe('Undo');
	});
});
