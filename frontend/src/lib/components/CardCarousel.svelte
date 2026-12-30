<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Component } from 'svelte';
	import ImageDisplayModal from './ImageDisplayModal.svelte';
	import ImageFrame from './ImageFrame.svelte';
	import NoPhoto from './shared/NoPhoto.svelte';
	import ChevronLeft from '~icons/mdi/chevron-left';
	import ChevronRight from '~icons/mdi/chevron-right';
	import ImageMultipleOutline from '~icons/mdi/image-multiple-outline';
	import type { ContentImage } from '#lib/types.js';

	interface Props {
		images?: ContentImage[];
		name?: string;
		/** Shown when there is no photo: an mdi icon component, or an emoji string (e.g. a category). */
		icon?: string | Component<any> | null;
		/** The address of a map of where it is, shown when there is no photo. */
		map?: string;
		/** Show the "2/5" counter when there are several photos. */
		showCount?: boolean;
		/** Opens this page instead of the photo. The card names the link itself. */
		href?: string;
	}

	let { images = [], name = '', icon = null, map = '', showCount = true, href }: Props = $props();

	let currentSlide = $state(0);
	let showImageModal = $state(false);
	let modalInitialIndex = $state(0);

	let sortedImages = $derived(
		[...images].sort((a, b) => Number(!!b.is_primary) - Number(!!a.is_primary))
	);

	// A new set of photos starts again at the first one.
	$effect(() => {
		if (sortedImages.length > 0) currentSlide = 0;
	});

	function changeSlide(direction: 'next' | 'prev') {
		if (direction === 'next' && currentSlide < sortedImages.length - 1) currentSlide += 1;
		else if (direction === 'prev' && currentSlide > 0) currentSlide -= 1;
	}

	function openImageModal(initialIndex: number = currentSlide) {
		modalInitialIndex = initialIndex;
		showImageModal = true;
	}
</script>

{#snippet photo()}
	<ImageFrame source={sortedImages[currentSlide].source} className="h-full w-full">
		<img
			src={sortedImages[currentSlide].image}
			class="h-full w-full object-cover transition-transform duration-500 motion-safe:group-hover:scale-105"
			alt={href ? '' : name || 'Image'}
			loading="lazy"
		/>
	</ImageFrame>
{/snippet}

{#if showImageModal && sortedImages.length > 0}
	<ImageDisplayModal
		images={sortedImages}
		initialIndex={modalInitialIndex}
		on:close={() => (showImageModal = false)}
		{name}
	/>
{/if}

<figure class="relative aspect-[16/10] w-full overflow-hidden bg-base-200">
	{#if sortedImages.length > 0}
		{#if href}
			<a {href} class="group block h-full w-full" tabindex="-1" aria-hidden="true">
				{@render photo()}
			</a>
		{:else}
			<button
				type="button"
				onclick={(e) => {
					e.stopPropagation();
					openImageModal(currentSlide);
				}}
				class="group block h-full w-full cursor-zoom-in"
				aria-label={name || 'Image'}
			>
				{@render photo()}
			</button>
		{/if}

		{#if sortedImages.length > 1}
			{#if currentSlide > 0}
				<button
					type="button"
					onclick={(e) => {
						e.stopPropagation();
						changeSlide('prev');
					}}
					class="btn btn-circle btn-xs absolute start-2 top-1/2 -translate-y-1/2 border-none bg-base-100/85 text-base-content shadow-sm backdrop-blur-sm"
					aria-label={$t('adventures.previous_image')}
				>
					<ChevronLeft class="h-4 w-4" />
				</button>
			{/if}
			{#if currentSlide < sortedImages.length - 1}
				<button
					type="button"
					onclick={(e) => {
						e.stopPropagation();
						changeSlide('next');
					}}
					class="btn btn-circle btn-xs absolute end-2 top-1/2 -translate-y-1/2 border-none bg-base-100/85 text-base-content shadow-sm backdrop-blur-sm"
					aria-label={$t('adventures.next_image')}
				>
					<ChevronRight class="h-4 w-4" />
				</button>
			{/if}
			{#if showCount}
				<span
					class="pointer-events-none absolute bottom-2 end-2 inline-flex items-center gap-1 rounded-full bg-base-100/85 px-2 py-0.5 text-xs font-medium text-base-content shadow-xs backdrop-blur-sm"
				>
					<ImageMultipleOutline class="h-3.5 w-3.5" />
					{currentSlide + 1}/{sortedImages.length}
				</span>
			{/if}
		{/if}
	{:else}
		<svelte:element
			this={href ? 'a' : 'div'}
			{href}
			tabindex={href ? -1 : undefined}
			class="block h-full w-full"
			aria-hidden="true"
		>
			<NoPhoto {icon} {name} {map} />
		</svelte:element>
	{/if}
</figure>
