<!-- A search box for a place, with what it finds listed below. The text stays with the parent. -->
<script lang="ts">
	import { onDestroy, type Component, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import { providerLabel, searchPlaces } from '#lib/map/places.js';
	import type { PlaceSearchResult } from '#lib/types.js';
	import SearchIcon from '~icons/mdi/magnify';
	import ClearIcon from '~icons/mdi/close';
	import LocateIcon from '~icons/mdi/crosshairs-gps';
	import PinIcon from '~icons/mdi/map-marker';
	import StarIcon from '~icons/mdi/star';

	interface Props {
		id: string;
		value: string;
		label: string;
		/** Shown in the box, before the text: "From". */
		prefix?: string;
		placeholder?: string;
		icon?: Component<any>;
		/** Work is under way on what was picked. */
		busy?: boolean;
		/** What to search for, given the text. */
		query?: (text: string) => string;
		onpick: (place: PlaceSearchResult, typed: string) => void;
		onclear: () => void;
		/** Offers the current location while the box is empty. */
		onlocate?: () => void;
		/** Below the box as long as nothing is found, with how the last search ended. */
		empty?: Snippet<[outcome: 'none' | 'failed' | null]>;
	}

	let {
		id,
		value = $bindable(),
		label,
		prefix,
		placeholder,
		icon: Icon = SearchIcon,
		busy = false,
		query = (text) => text,
		onpick,
		onclear,
		onlocate,
		empty
	}: Props = $props();

	let results: PlaceSearchResult[] = $state([]);
	let provider: string | null = $state(null);
	let searching = $state(false);
	let outcome: 'none' | 'failed' | null = $state(null);
	let timer: ReturnType<typeof setTimeout>;
	// Only the latest search may fill the list.
	let latest = 0;

	function reset() {
		clearTimeout(timer);
		latest++;
		searching = false;
		results = [];
		outcome = null;
	}

	function handleInput() {
		clearTimeout(timer);
		timer = setTimeout(search, 300);
	}

	function handleKeydown(event: KeyboardEvent) {
		// Enter also confirms a word in Chinese or Japanese input.
		if (event.key !== 'Enter' || event.isComposing) return;
		// Not the form around it.
		event.preventDefault();
		void search();
	}

	/** Also for text that was filled in rather than typed. */
	export async function search() {
		clearTimeout(timer);
		const text = value.trim();
		if (text.length < 3) return reset();
		const mine = ++latest;
		searching = true;
		outcome = null;
		try {
			const found = await searchPlaces(query(text));
			if (mine !== latest) return;
			results = found.results;
			outcome = results.length ? null : 'none';
			provider = providerLabel(found.provider_used);
		} catch (error) {
			console.error('Search error:', error);
			if (mine === latest) [results, outcome] = [[], 'failed'];
		} finally {
			if (mine === latest) searching = false;
		}
	}

	function pick(place: PlaceSearchResult) {
		reset();
		onpick(place, value);
	}

	// Moving on to another field keeps the text as typed.
	function handleFocusOut(event: FocusEvent) {
		const next = event.relatedTarget as Node | null;
		if (next && !(event.currentTarget as HTMLElement).contains(next)) reset();
	}

	onDestroy(reset);
</script>

<div onfocusout={handleFocusOut}>
	<label class="input h-12 w-full">
		<Icon class="h-5 w-5 shrink-0 {prefix ? 'text-primary' : 'text-base-content/70'}" />
		{#if prefix}<span class="shrink-0 text-sm text-base-content/70">{prefix}</span>{/if}
		<input
			type="text"
			{id}
			bind:value
			oninput={handleInput}
			onkeydown={handleKeydown}
			autocomplete="off"
			maxlength="200"
			aria-label={label}
			{placeholder}
			class="min-w-0"
		/>
		{#if searching || busy}
			<span class="loading loading-spinner loading-sm shrink-0"></span>
		{:else if value}
			<button
				type="button"
				class="btn btn-ghost btn-square btn-xs"
				aria-label={$t('adventures.clear')}
				onclick={() => {
					reset();
					onclear();
				}}
			>
				<ClearIcon class="h-4 w-4" />
			</button>
		{:else if onlocate}
			<button
				type="button"
				class="btn btn-ghost btn-square btn-xs text-primary"
				aria-label={$t('adventures.use_current_location')}
				title={$t('adventures.use_current_location')}
				onclick={onlocate}
			>
				<LocateIcon class="h-4 w-4" />
			</button>
		{/if}
	</label>

	{#if results.length > 0}
		<ul class="mt-2 max-h-72 divide-y divide-base-300/60 overflow-y-auto sm:max-h-80">
			{#each results as result, index (index)}
				<li>
					<button
						type="button"
						class="flex w-full items-start gap-3 rounded-field px-2 py-2.5 text-start hover:bg-base-200"
						onclick={() => pick(result)}
					>
						<PinIcon class="mt-0.5 h-5 w-5 shrink-0 text-primary" />
						<span class="min-w-0 flex-1">
							<span class="block text-sm font-semibold wrap-anywhere">{result.name}</span>
							<span class="block text-xs text-base-content/70 wrap-anywhere">{result.location}</span
							>
						</span>
						{#if result.rating}
							<span class="flex shrink-0 items-center gap-1 text-xs">
								<StarIcon class="h-3.5 w-3.5 text-warning" />{result.rating}
							</span>
						{/if}
					</button>
				</li>
			{/each}
		</ul>
		{#if provider}<p class="mt-2 text-xs text-base-content/70">{provider}</p>{/if}
	{:else}
		{@render empty?.(outcome)}
	{/if}
</div>
