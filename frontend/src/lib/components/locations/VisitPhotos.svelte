<script lang="ts">
	import type { ContentImage } from '#lib/types.js';
	import { uploadVisitPhotos } from '#lib/images.js';
	import { addToast } from '#lib/toasts.js';
	import { t } from 'svelte-i18n';
	import ImageDisplayModal from '../ImageDisplayModal.svelte';
	import ImagePlus from '~icons/mdi/image-plus';

	interface Props {
		visitId: string;
		images?: ContentImage[];
		/** Whether the viewer may add photos (the location owner, a traveler, an editor). */
		canAdd?: boolean;
		onchange?: (images: ContentImage[]) => void;
	}

	let { visitId, images = [], canAdd = false, onchange }: Props = $props();

	let uploading = $state(false);
	let openAt: number | null = $state(null);

	async function add(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const files = Array.from(input.files ?? []);
		if (files.length === 0) return;
		uploading = true;
		const { added, failed } = await uploadVisitPhotos(visitId, files);
		if (failed) addToast('error', $t('adventures.image_upload_error'));
		uploading = false;
		input.value = '';
		if (added.length > 0) onchange?.([...images, ...added]);
	}
</script>

{#if images.length > 0 || canAdd}
	<div class="mt-3 flex flex-wrap items-center gap-2" data-testid="visit-photos">
		{#each images as image, index (image.id)}
			<button
				type="button"
				class="h-14 w-14 overflow-hidden rounded-lg border border-base-300 bg-base-200"
				aria-label={$t('visits.visit_photo', { values: { number: index + 1 } })}
				onclick={() => (openAt = index)}
			>
				<img src={image.image} alt="" loading="lazy" class="h-full w-full object-cover" />
			</button>
		{/each}
		{#if canAdd}
			<label
				class="flex h-14 w-14 cursor-pointer items-center justify-center rounded-lg border border-dashed border-base-300 text-base-content/60 hover:border-primary hover:text-primary"
				title={$t('visits.add_photos')}
			>
				{#if uploading}
					<span class="loading loading-spinner loading-xs"></span>
				{:else}
					<ImagePlus class="h-5 w-5" aria-hidden="true" />
				{/if}
				<span class="sr-only">{$t('visits.add_photos')}</span>
				<input
					type="file"
					accept="image/*"
					multiple
					class="hidden"
					disabled={uploading}
					onchange={add}
				/>
			</label>
		{/if}
	</div>
{/if}

{#if openAt !== null}
	<ImageDisplayModal {images} initialIndex={openAt} on:close={() => (openAt = null)} />
{/if}
