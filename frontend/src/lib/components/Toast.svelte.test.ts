import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { get } from 'svelte/store';
import { addToast, toasts } from '#lib/toasts.js';
import Toast from './Toast.svelte';

afterEach(() => toasts.set([]));

describe('Toast action', () => {
	it('renders the action as a button; clicking runs it once and dismisses the toast', async () => {
		const run = vi.fn();
		render(Toast);
		addToast('info', 'Moved', undefined, { label: 'Undo', run });
		const undo = page.getByRole('button', { name: 'Undo' });
		await expect.element(undo).toBeVisible();
		await undo.click();
		expect(run).toHaveBeenCalledTimes(1);
		expect(get(toasts)).toHaveLength(0);
		await expect.element(page.getByText('Moved')).not.toBeInTheDocument();
	});

	it('renders no action button for a plain toast', async () => {
		render(Toast);
		addToast('info', 'Plain');
		await expect.element(page.getByText('Plain')).toBeVisible();
		expect(page.getByRole('button', { name: 'Undo' }).elements()).toHaveLength(0);
	});
});
