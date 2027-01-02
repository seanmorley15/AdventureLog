<script lang="ts">
	import UserCard from '#lib/components/cards/UserCard.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import type { PageData } from './$types';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onDestroy, tick, untrack } from 'svelte';
	import { t } from 'svelte-i18n';

	import AccountGroup from '~icons/mdi/account-group';
	import Filter from '~icons/mdi/filter-variant';
	import Sort from '~icons/mdi/sort';
	import SearchIcon from '~icons/mdi/magnify';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	let users = $derived(data.props.users);
	let count = $derived(data.props.count);
	let currentPage = $derived(data.props.page);
	let totalPages = $derived(data.props.totalPages);
	let filterCount = $derived((data.props.q ? 1 : 0) + (data.props.staff ? 1 : 0));

	// The address holds the search, the filters and the page; the server does the rest.
	function show(changes: Record<string, string | null>) {
		clearTimeout(typing);
		const url = new URL(page.url.href);
		const q = searchText.trim();
		for (const [key, value] of Object.entries({ page: null, q, ...changes })) {
			if (value) url.searchParams.set(key, value);
			else url.searchParams.delete(key);
		}
		return goto(`${url.pathname}${url.search}`, { reset: false });
	}

	let typing: ReturnType<typeof setTimeout> | undefined;
	let searchInput: HTMLInputElement | undefined = $state();
	let searchText = $state(untrack(() => data.props.q));
	function search() {
		clearTimeout(typing);
		typing = setTimeout(() => void show({}), 300);
	}
	// Going back or forward changes the search too, but never what is being typed.
	$effect(() => {
		const q = data.props.q;
		if (document.activeElement !== searchInput) searchText = q;
	});
	onDestroy(() => clearTimeout(typing));

	let results: HTMLElement | undefined = $state();
	async function changePage(n: number) {
		await show({ page: String(n) });
		// The new page opens at its first card, not where the last one was left.
		await tick();
		results?.focus({ preventScroll: true });
		results?.scrollIntoView({ block: 'start' });
	}

	function clearFilters() {
		searchText = '';
		void show({ q: null, show: null });
	}
</script>

<svelte:head>
	<meta name="description" content={$t('users.page_description')} />
</svelte:head>

<ListPage
	title={$t('navbar.find_people')}
	icon={AccountGroup}
	subtitle={$t('users.count', { values: { count } })}
	{filters}
	{filterCount}
	resultCount={count}
	onClearFilters={clearFilters}
>
	{#snippet controls()}
		<label class="input w-full sm:max-w-md">
			<SearchIcon class="h-4 w-4 text-base-content/70" />
			<input
				type="search"
				placeholder={$t('users.search_placeholder')}
				aria-label={$t('users.search_placeholder')}
				bind:this={searchInput}
				bind:value={searchText}
				oninput={search}
			/>
		</label>
	{/snippet}

	{#if count === 0 && filterCount === 0}
		<EmptyState
			icon={AccountGroup}
			title={$t('users.no_users_found')}
			text={$t('users.no_users_desc')}
		/>
	{:else if count === 0}
		<EmptyState icon={SearchIcon} title={$t('users.no_match')} text={$t('users.no_match_desc')}>
			<button type="button" class="btn btn-primary" onclick={clearFilters}>
				{$t('worldtravel.clear_filters')}
			</button>
		</EmptyState>
	{:else}
		<div
			bind:this={results}
			tabindex="-1"
			class="grid scroll-mt-56 grid-cols-1 gap-4 outline-none sm:grid-cols-2 sm:gap-6 xl:grid-cols-3 2xl:grid-cols-4"
		>
			{#each users as user (user.uuid)}
				<UserCard {user} />
			{/each}
		</div>
		{#if totalPages > 1}
			<nav class="mt-8 flex items-center justify-center gap-2" aria-label={$t('adventures.pages')}>
				<button
					type="button"
					class="btn"
					disabled={currentPage <= 1}
					onclick={() => changePage(currentPage - 1)}
				>
					{$t('adventures.previous')}
				</button>
				<span class="px-2 text-sm whitespace-nowrap">
					{$t('adventures.page_n_of_total', { values: { n: currentPage, total: totalPages } })}
				</span>
				<button
					type="button"
					class="btn"
					disabled={currentPage >= totalPages}
					onclick={() => changePage(currentPage + 1)}
				>
					{$t('adventures.next')}
				</button>
			</nav>
		{/if}
	{/if}
</ListPage>

{#snippet filters()}
	<FilterSection title={$t('adventures.show')} icon={Filter}>
		<SegmentedControl
			label={$t('adventures.show')}
			options={[
				{ value: 'all', label: $t('adventures.all') },
				{ value: 'staff', label: $t('settings.admin') }
			]}
			value={data.props.staff ? 'staff' : 'all'}
			onChange={(value) => void show({ show: value === 'staff' ? value : null })}
		/>
	</FilterSection>
	<FilterSection title={$t('adventures.sort')} icon={Sort}>
		<SegmentedControl
			label={$t('adventures.sort')}
			options={[
				{ value: 'name', label: $t('users.sort_name') },
				{ value: 'recent', label: $t('users.sort_recent') }
			]}
			value={data.props.sort}
			onChange={(value) => void show({ sort: value === 'recent' ? value : null })}
		/>
	</FilterSection>
{/snippet}
