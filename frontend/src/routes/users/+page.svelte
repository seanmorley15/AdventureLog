<script lang="ts">
	import UserCard from '#lib/components/cards/UserCard.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import type { User } from '#lib/types.js';
	import type { PageData } from './$types';
	import { t } from 'svelte-i18n';

	import AccountGroup from '~icons/mdi/account-group';
	import Filter from '~icons/mdi/filter-variant';
	import Sort from '~icons/mdi/sort';
	import SearchIcon from '~icons/mdi/magnify';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	let users: User[] = $derived(data.props.users);
	let searchQuery = $state('');
	let sortBy = $state<'name' | 'recent'>('name');
	let filterStaff = $state<'all' | 'staff'>('all');

	let filteredUsers = $derived(
		users
			.filter((user) => {
				if (filterStaff === 'staff' && !user.is_staff) return false;
				const q = searchQuery.trim().toLowerCase();
				if (!q) return true;
				const name = [user.first_name, user.last_name].filter(Boolean).join(' ').toLowerCase();
				return name.includes(q) || user.username.toLowerCase().includes(q);
			})
			.sort((a, b) => {
				if (sortBy === 'recent') {
					const aTime = a.date_joined ? new Date(a.date_joined).getTime() : 0;
					const bTime = b.date_joined ? new Date(b.date_joined).getTime() : 0;
					return bTime - aTime;
				}
				const aName = (a.first_name || a.username).toLowerCase();
				const bName = (b.first_name || b.username).toLowerCase();
				return aName.localeCompare(bName);
			})
	);

	let filterCount = $derived((searchQuery.trim() ? 1 : 0) + (filterStaff === 'staff' ? 1 : 0));

	function clearFilters() {
		searchQuery = '';
		filterStaff = 'all';
	}
</script>

<svelte:head>
	<meta name="description" content={$t('users.page_description')} />
</svelte:head>

<ListPage
	title={$t('navbar.find_people')}
	icon={AccountGroup}
	subtitle={$t('users.count', { values: { count: filteredUsers.length } })}
	{filters}
	{filterCount}
	resultCount={filteredUsers.length}
	onClearFilters={clearFilters}
>
	{#snippet controls()}
		<label class="input w-full sm:max-w-md">
			<SearchIcon class="h-4 w-4 text-base-content/70" />
			<input
				type="search"
				placeholder={$t('users.search_placeholder')}
				aria-label={$t('users.search_placeholder')}
				bind:value={searchQuery}
			/>
		</label>
	{/snippet}

	{#if users.length === 0}
		<EmptyState
			icon={AccountGroup}
			title={$t('users.no_users_found')}
			text={$t('users.no_users_desc')}
		/>
	{:else if filteredUsers.length === 0}
		<EmptyState icon={SearchIcon} title={$t('users.no_match')} text={$t('users.no_match_desc')}>
			<button type="button" class="btn btn-primary" onclick={clearFilters}>
				{$t('worldtravel.clear_filters')}
			</button>
		</EmptyState>
	{:else}
		<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6 xl:grid-cols-3 2xl:grid-cols-4">
			{#each filteredUsers as user (user.uuid)}
				<UserCard {user} />
			{/each}
		</div>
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
			value={filterStaff}
			onChange={(value) => (filterStaff = value)}
		/>
	</FilterSection>
	<FilterSection title={$t('adventures.sort')} icon={Sort}>
		<SegmentedControl
			label={$t('adventures.sort')}
			options={[
				{ value: 'name', label: $t('users.sort_name') },
				{ value: 'recent', label: $t('users.sort_recent') }
			]}
			value={sortBy}
			onChange={(value) => (sortBy = value)}
		/>
	</FilterSection>
{/snippet}
