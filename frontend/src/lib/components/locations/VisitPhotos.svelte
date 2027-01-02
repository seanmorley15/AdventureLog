<script lang="ts">
	import type { ContentImage, Visit } from '#lib/types.js';
	import { t } from 'svelte-i18n';
	import ImageDisplayModal from '../ImageDisplayModal.svelte';
	import VisitPhotoDialog from './VisitPhotoDialog.svelte';
	import ImagePlus from '~icons/mdi/image-plus';

	interface Props {
		visit: Pick<Visit, 'id' | 'start_date' | 'end_date' | 'timezone' | 'images'>;
		/** The location's name, for the photo dialog. */
		name?: string;
		/** Whether the viewer may edit the visit, so add and remove its photos. */
		canAdd?: boolean;
		onchange?: (images: ContentImage[]) => void;
	}

	let { visit, name = '', canAdd = false, onchange }: Props = $props();

	const images = $derived(visit.images ?? []);
	let managing = $state(false);
	let openAt: number | null = $state(null);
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
			<button
				type="button"
				class="flex h-14 w-14 items-center justify-center rounded-lg border border-dashed border-base-300 text-base-content/70 hover:border-primary hover:text-primary"
				title={$t('visits.add_photos')}
				onclick={() => (managing = true)}
			>
				<ImagePlus class="h-5 w-5" aria-hidden="true" />
				<span class="sr-only">{$t('visits.add_photos')}</span>
			</button>
		{/if}
	</div>
{/if}

{#if openAt !== null}
	<ImageDisplayModal {images} initialIndex={openAt} on:close={() => (openAt = null)} />
{/if}

{#if managing}
	<VisitPhotoDialog
		{visit}
		{name}
		onchange={(next) => onchange?.(next)}
		onClose={() => (managing = false)}
	/>
{/if}
