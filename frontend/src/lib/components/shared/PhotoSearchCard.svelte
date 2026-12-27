<!-- Search one source (Wikipedia, Google) for photos: a box, what it finds, and the photos to add. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import CheckIcon from '~icons/mdi/check';
	import ClearIcon from '~icons/mdi/close';
	import SearchIcon from '~icons/mdi/magnify';

	export type FoundPhoto = { source: string; title: string; detail?: string };

	interface Props {
		title: string;
		placeholder: string;
		value: string;
		busy: boolean;
		/** Nothing found, or what went wrong. */
		message?: string;
		photos: FoundPhoto[];
		photosTitle: string;
		onsearch: () => void;
		/** Add this photo. The results stay open for more. */
		onpick: (photo: FoundPhoto) => void;
		onclosephotos: () => void;
		onclear: () => void;
		/** Shown while there are no photos. */
		children?: Snippet;
	}

	let {
		title,
		placeholder,
		value = $bindable(),
		busy,
		message = '',
		photos,
		photosTitle,
		onsearch,
		onpick,
		onclosephotos,
		onclear,
		children
	}: Props = $props();

	function handleKeydown(event: KeyboardEvent) {
		// Enter also confirms a word in Chinese or Japanese input.
		if (event.key !== 'Enter' || event.isComposing) return;
		event.preventDefault();
		if (!busy && value.trim()) onsearch();
	}
</script>

<div class="bg-base-200/40 p-4 rounded-lg border border-base-300">
	<h4 class="font-medium mb-3 text-base-content/70">{title}</h4>
	<div class="flex gap-2">
		<label class="input min-w-0 flex-1">
			<SearchIcon class="h-5 w-5 shrink-0 text-base-content/70" />
			<input
				type="text"
				bind:value
				onkeydown={handleKeydown}
				autocomplete="off"
				aria-label={title}
				{placeholder}
				class="min-w-0"
			/>
			{#if busy}
				<span class="loading loading-spinner loading-sm shrink-0"></span>
			{:else if value}
				<button
					type="button"
					class="btn btn-ghost btn-square btn-xs"
					aria-label={$t('adventures.clear')}
					onclick={onclear}
				>
					<ClearIcon class="h-4 w-4" />
				</button>
			{/if}
		</label>
		<button
			type="button"
			class="btn btn-primary"
			disabled={busy || !value.trim()}
			onclick={onsearch}
		>
			{$t('navbar.search')}
		</button>
	</div>

	{#if message}
		<p class="mt-2 text-sm text-base-content/70" role="status">{message}</p>
	{/if}

	{#if photos.length > 0}
		<div class="mt-4 mb-3 flex items-center justify-between gap-2">
			<span class="min-w-0 truncate text-sm text-base-content/70">{photosTitle}</span>
			<button
				type="button"
				class="btn btn-ghost btn-xs"
				aria-label={$t('about.close')}
				onclick={onclosephotos}
			>
				<ClearIcon class="h-4 w-4" />
			</button>
		</div>
		<div class="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-96 overflow-y-auto">
			{#each photos as photo, i (photo.source + i)}
				<button
					type="button"
					class="card bg-base-100 border border-base-300 hover:border-primary hover:shadow-lg transition-all duration-200 cursor-pointer group"
					onclick={() => onpick(photo)}
					disabled={busy}
				>
					<figure class="aspect-square bg-base-200 overflow-hidden">
						<img
							src={photo.source}
							alt={photo.title}
							class="w-full h-full object-cover transition-transform group-hover:scale-105"
							loading="lazy"
						/>
					</figure>
					<div class="card-body p-2">
						<h4 class="text-xs font-medium line-clamp-1 text-start" title={photo.title}>
							{photo.title}
						</h4>
						{#if photo.detail}
							<span class="truncate text-start text-xs text-base-content/70">{photo.detail}</span>
						{/if}
					</div>
					<div
						class="absolute inset-0 bg-primary/10 opacity-0 group-hover:opacity-100 transition-opacity duration-200 flex items-center justify-center rounded-2xl"
					>
						<div class="btn btn-primary btn-sm gap-2">
							<CheckIcon class="h-4 w-4" />
							{$t('adventures.select')}
						</div>
					</div>
				</button>
			{/each}
		</div>
	{:else}
		{@render children?.()}
	{/if}
</div>
