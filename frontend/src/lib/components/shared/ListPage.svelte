<script lang="ts">
	import type { Component, Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import FilterDrawer from './FilterDrawer.svelte';
	import PageHeader, { type HeaderStat } from './PageHeader.svelte';
	import FilterIcon from '~icons/mdi/filter-variant';
	import Plus from '~icons/mdi/plus';

	interface Props {
		title: string;
		/** The pages above this one, outermost first. */
		trail?: { label: string; href: string }[];
		icon?: Component<any>;
		image?: string | null;
		subtitle?: string;
		stats?: HeaderStat[];
		/** Sections of the filter panel, beside the list on wide screens and a drawer on others. */
		filters?: Snippet;
		/** How many filters narrow the list, shown on the closed drawer's button. */
		filterCount?: number;
		/** How many items the list has now. */
		resultCount: number;
		onClearFilters: () => void;
		/** Buttons right of the title. */
		actions?: Snippet;
		/** A row under the title: tabs or a search field. */
		controls?: Snippet;
		/** The + button, where the bottom bar has none. */
		add?: { label: string; onclick: () => void };
		children: Snippet;
	}

	let {
		title,
		trail,
		icon,
		image,
		subtitle,
		stats,
		filters,
		filterCount = 0,
		resultCount,
		onClearFilters,
		actions: headerActions,
		controls,
		add,
		children
	}: Props = $props();

	let drawerOpen = $state(false);
	/** Shared with the page as `--page-header-height`, for what sticks below the header on wide screens. */
	let headerHeight = $state(0);
	let drawer: FilterDrawer | undefined = $state();
</script>

<div
	style:--page-header-height="{headerHeight}px"
	class="group/list min-h-[calc(100dvh-var(--navbar-height)-var(--dock-h))] bg-gradient-to-br from-base-200 via-base-100 to-base-200"
>
	<FilterDrawer
		bind:this={drawer}
		bind:open={drawerOpen}
		activeCount={filterCount}
		resultsLabel={$t('adventures.show_results', { values: { count: resultCount } })}
		onClear={onClearFilters}
		{filters}
	>
		<PageHeader
			{title}
			{trail}
			{icon}
			{image}
			{subtitle}
			{stats}
			children={controls}
			bind:height={headerHeight}
		>
			{#snippet actions()}
				{@render headerActions?.()}
				<!-- Beside the list on wide screens, but after it for the keyboard: there this shows on
				     focus and goes to them. -->
				{#if filters}<button
						type="button"
						class="btn btn-outline btn-sm bg-base-100 max-sm:px-2.5 lg:not-focus:sr-only"
						aria-label={$t('adventures.filters')}
						title={$t('adventures.filters')}
						aria-expanded={drawerOpen}
						onclick={() => drawer?.show()}
					>
						<FilterIcon class="h-5 w-5" />
						<span class="max-sm:hidden">{$t('adventures.filters')}</span>
						{#if filterCount > 0}
							<span class="badge badge-primary badge-sm">{filterCount}</span>
						{/if}
					</button>{/if}
			{/snippet}
		</PageHeader>

		<!-- Room under the list, so the + button never covers the last card's menu. -->
		<div class="mx-auto max-w-screen-2xl px-4 pt-4 pb-24 sm:px-6 sm:pt-6 with-dock:pb-8">
			{@render children()}
		</div>
	</FilterDrawer>

	{#if add && !drawerOpen}
		<!-- Out of the way of an open menu, which can reach the corner it sits in. -->
		<button
			type="button"
			class="btn btn-primary btn-circle fixed end-6 bottom-6 z-30 h-14 w-14 shadow-xl transition-shadow hover:shadow-2xl group-has-[.dropdown-open]/list:hidden with-dock:hidden"
			aria-label={add.label}
			title={add.label}
			onclick={add.onclick}
		>
			<Plus class="h-7 w-7" />
		</button>
	{/if}
</div>
