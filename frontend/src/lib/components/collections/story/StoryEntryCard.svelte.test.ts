import { describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../../locales/en.json';
import StoryEntryCard from './StoryEntryCard.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

describe('StoryEntryCard transportation photos', () => {
	it('shows attached photos and opens the selected image', async () => {
		const onPhotos = vi.fn();
		const images = [
			{ id: 'local', image: '/media/local.jpg' },
			{ id: 'immich', image: '/media/immich.jpg' }
		];
		render(StoryEntryCard as any, {
			entry: {
				kind: 'transportation',
				key: 'transport-1',
				item: null,
				object: { name: 'Train', type: 'Train', images }
			},
			dateFormat: '24h',
			color: '#000',
			onPhotos
		});

		const buttons = page.getByRole('button', {
			name: en.story.open_photo.replace('{name}', 'Train')
		});
		await expect.element(buttons.nth(1)).toBeVisible();
		await buttons.nth(1).click();
		expect(onPhotos).toHaveBeenCalledWith(images, 1, 'Train');
	});
});
