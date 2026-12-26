<script lang="ts">
	import { tick, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import FilterIcon from '~icons/mdi/filter-variant';
	import Close from '~icons/mdi/close';

	interface Props {
		open: boolean;
		/** How many filters narrow the list. Sorting is not one. */
		activeCount?: number;
		/** The button that closes the drawer: "Show 24 results". */
		resultsLabel: string;
		onClear: () => void;
		/** Without any there is no panel, only the content. */
		filters?: Snippet;
		children: Snippet;
	}

	let {
		open = $bindable(),
		activeCount = 0,
		resultsLabel,
		onClear,
		filters,
		children
	}: Props = $props();

	const uid = $props.id();
	let panel: HTMLElement | null = $state(null);

	/** Opens the drawer; beside the list, where it is always open, goes to its first control. */
	export function show() {
		if (window.matchMedia('(min-width: 64rem)').matches) panel?.focus();
		else open = true;
	}

	let closeButton: HTMLButtonElement | null = $state(null);
	let opener: HTMLElement | null = null;

	// Below 1024 px it is a drawer over the page: focus goes in, and back out when it closes.
	$effect(() => {
		if (open) {
			opener = document.activeElement as HTMLElement | null;
			void tick().then(() => closeButton?.focus());
		} else {
			opener?.focus();
			opener = null;
		}
	});

	function handleKeydown(event: KeyboardEvent) {
		// A dialog opened from the drawer closes first.
		if (event.key === 'Escape' && open && !document.querySelector('dialog[open]')) open = false;
	}
</script>

<svelte:window
	onkeydown={handleKeydown}
	onresize={() => {
		if (open && window.matchMedia('(min-width: 64rem)').matches) open = false;
	}}
/>

<div class={['drawer', filters && 'lg:drawer-open']}>
	<input type="checkbox" class="drawer-toggle" tabindex="-1" aria-hidden="true" checked={open} />

	<div class="drawer-content min-w-0" inert={open}>
		{@render children()}
	</div>

	{#if filters}
		<!-- Visible at once when it opens: focus cannot go into something still hidden. -->
		<div
			class={[
				'drawer-side z-50 lg:top-(--navbar-height) lg:z-10 lg:h-[calc(100dvh-var(--navbar-height))]',
				open && 'visible transition-opacity'
			]}
		>
			<button
				type="button"
				class="drawer-overlay lg:hidden"
				tabindex="-1"
				aria-label={$t('about.close')}
				onclick={() => (open = false)}
			></button>
			<div
				bind:this={panel}
				tabindex="-1"
				role={open ? 'dialog' : 'region'}
				aria-modal={open || undefined}
				aria-labelledby="{uid}-title"
				class="flex h-full w-80 max-w-[85vw] outline-none flex-col border-base-300 bg-base-100 lg:border-r"
			>
				<div class="flex items-center justify-between gap-2 px-5 pt-4 pb-2">
					<h2 id="{uid}-title" class="flex items-center gap-3 text-xl font-bold">
						<span class="rounded-lg bg-primary/10 p-2">
							<FilterIcon class="h-5 w-5 text-primary" />
						</span>
						{$t('adventures.filters')}
					</h2>
					<button
						type="button"
						bind:this={closeButton}
						class="btn btn-square btn-ghost btn-sm lg:hidden"
						aria-label={$t('about.close')}
						onclick={() => (open = false)}
					>
						<Close class="h-5 w-5" />
					</button>
				</div>

				<div class="scrollbar-slim min-h-0 flex-1 space-y-5 overflow-y-auto px-5 pt-2 pb-5">
					{@render filters()}
				</div>

				<div
					class={[
						'flex flex-col gap-2 border-t border-base-300 px-5 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]',
						activeCount === 0 && 'lg:hidden'
					]}
				>
					<button
						type="button"
						class="btn h-auto min-h-(--size) btn-primary lg:hidden"
						onclick={() => (open = false)}
					>
						{resultsLabel}
					</button>
					{#if activeCount > 0}
						<button type="button" class="btn btn-ghost" onclick={onClear}>
							{$t('worldtravel.clear_filters')}
							<span class="badge badge-sm">{activeCount}</span>
						</button>
					{/if}
				</div>
			</div>
		</div>
	{/if}
</div>
