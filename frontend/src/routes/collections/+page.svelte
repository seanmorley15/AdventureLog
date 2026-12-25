<script lang="ts">
	import { apiErrorMessage } from '#lib/api/index.js';

	import { goto, refreshAll } from '$app/navigation';
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import CollectionCard from '#lib/components/cards/CollectionCard.svelte';
	import ImportCollectionDialog from '#lib/components/collections/ImportCollectionDialog.svelte';
	import CollectionModal from '#lib/components/collections/CollectionModal.svelte';
	import type { Collection, CollectionInvite, SlimCollection } from '#lib/types.js';
	import { t } from 'svelte-i18n';

	import Plus from '~icons/mdi/plus';
	import Archive from '~icons/mdi/archive';
	import Share from '~icons/mdi/share-variant';
	import CollectionIcon from '~icons/mdi/folder-multiple';
	import ProgressClock from '~icons/mdi/progress-clock';
	import Sort from '~icons/mdi/sort';
	import Upload from '~icons/mdi/upload';
	import MailIcon from '~icons/mdi/email';
	import CheckIcon from '~icons/mdi/check';
	import CloseIcon from '~icons/mdi/close';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import { addToast } from '#lib/toasts.js';
	import LeaveCollectionDialog from '#lib/components/collections/LeaveCollectionDialog.svelte';
	import { dateFormatFromUser, formatLocalDate } from '#lib/dateFormat.js';

	interface Props {
		data: any;
	}

	let { data }: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(data.user));

	let collections: SlimCollection[] = $state<SlimCollection[]>([]);
	let sharedCollections: SlimCollection[] = $state<SlimCollection[]>([]);
	let archivedCollections: SlimCollection[] = $state<SlimCollection[]>([]);

	let newType: 'trip' | 'folder' = $state('folder');
	let resultsPerPage: number = 25;
	let isShowingCollectionModal: boolean = $state(false);
	let activeView = $state<'owned' | 'shared' | 'archived' | 'invites'>(
		page.url.searchParams.get('view') === 'invites' ? 'invites' : 'owned'
	);

	// A link to ?view=invites from the inbox while already here switches the tab; the user's own
	// tab clicks do not touch the URL, so they are left alone.
	const viewParam = $derived(page.url.searchParams.get('view'));
	$effect(() => {
		if (viewParam === 'invites') activeView = 'invites';
	});

	let next: string | null = $derived(data.props.next || null);
	let previous: string | null = $derived(data.props.previous || null);
	let serverCount = $state(0);
	let loadedPageLength = $state(0);
	// The server's total, moved by whatever was added or removed on this page since it loaded.
	let count = $derived(Math.max(0, serverCount + collections.length - loadedPageLength));
	let totalPages = $derived(Math.ceil(count / resultsPerPage));
	let currentPage: number = $state(1);
	let orderBy = $state('updated_at');
	let orderDirection = $state('asc');
	let statusFilter = $state('');
	let typeFilter = $state('');

	let invites: CollectionInvite[] = $state<CollectionInvite[]>([]);

	$effect.pre(() => {
		// Read the page from `data`, not from `collections`: reading the state this effect
		// writes makes it re-run itself forever.
		const pageCollections = data.props.adventures || [];
		collections = pageCollections;
		sharedCollections = data.props.sharedCollections || [];
		archivedCollections = data.props.archivedCollections || [];
		serverCount = data.props.count || 0;
		loadedPageLength = pageCollections.length;
		currentPage = data.props.currentPage || 1;
		orderBy = data.props.order_by || 'updated_at';
		orderDirection = data.props.order_direction || 'asc';
		statusFilter = data.props.status || '';
		typeFilter = data.props.type || '';
		invites = data.props.invites || [];
	});

	let collectionToEdit: Collection | SlimCollection | null = $state(null);

	let currentCollections = $derived(
		activeView === 'owned'
			? collections
			: activeView === 'shared'
				? sharedCollections
				: activeView === 'archived'
					? archivedCollections
					: []
	);

	let currentCount = $derived(
		activeView === 'owned'
			? count
			: activeView === 'shared'
				? sharedCollections.length
				: activeView === 'archived'
					? archivedCollections.length
					: activeView === 'invites'
						? invites.length
						: 0
	);

	async function goToPage(pageNum: number) {
		const url = new URL(page.url.href);
		url.searchParams.set('page', pageNum.toString());
		await goto(url.toString(), { refreshAll: true, replace: true });
		if (data.props.adventures) {
			collections = data.props.adventures;
		}
		if (data.props.archivedCollections) {
			archivedCollections = data.props.archivedCollections;
		}
		currentPage = pageNum;
	}

	async function updateSort(by: string, direction: string) {
		const url = new URL(page.url.href);
		url.searchParams.set('order_by', by);
		url.searchParams.set('order_direction', direction);
		url.searchParams.set('page', '1'); // Reset to first page when sorting changes
		currentPage = 1;
		orderBy = by;
		orderDirection = direction;
		await goto(url.toString(), { refreshAll: true, replace: true });
		if (data.props.adventures) {
			collections = data.props.adventures;
		}
		if (data.props.sharedCollections) {
			sharedCollections = data.props.sharedCollections;
		}
		if (data.props.archivedCollections) {
			archivedCollections = data.props.archivedCollections;
		}
	}

	async function updateFilter(key: 'type' | 'status', value: string) {
		const url = new URL(page.url.href);
		if (url.searchParams.get('status') === 'folder') url.searchParams.delete('status');
		if (value) {
			url.searchParams.set(key, value);
		} else {
			url.searchParams.delete(key);
		}
		// A legacy ?status=folder link means type=folder; keep it when only the status changes.
		if (key === 'status' && page.url.searchParams.get('status') === 'folder') {
			url.searchParams.set('type', 'folder');
		}
		url.searchParams.set('page', '1'); // Reset to first page when filter changes
		currentPage = 1;
		if (key === 'type') typeFilter = value;
		else statusFilter = value;
		await goto(url.toString(), { refreshAll: true, replace: true });
		if (data.props.adventures) {
			collections = data.props.adventures;
		}
	}

	// The type and status filters narrow the owned list only.
	let activeFilterCount = $derived(
		activeView === 'owned' ? (typeFilter ? 1 : 0) + (statusFilter ? 1 : 0) : 0
	);

	async function clearFilters() {
		const url = new URL(page.url.href);
		for (const key of ['type', 'status', 'page']) url.searchParams.delete(key);
		typeFilter = '';
		statusFilter = '';
		currentPage = 1;
		await goto(url.toString(), { refreshAll: true, replace: true });
		if (data.props.adventures) collections = data.props.adventures;
	}

	let isImportOpen = $state(false);

	function deleteCollection(event: CustomEvent<string>) {
		const collectionId = event.detail;
		collections = collections.filter((collection) => collection.id !== collectionId);
		sharedCollections = sharedCollections.filter((collection) => collection.id !== collectionId);
		archivedCollections = archivedCollections.filter(
			(collection) => collection.id !== collectionId
		);
	}

	function archiveCollection(event: CustomEvent<string>) {
		const collectionId = event.detail;
		console.log('Archiving collection with ID:', collectionId);
		// Find the collection in owned collections
		const collectionToArchive = collections.find((collection) => collection.id === collectionId);

		if (collectionToArchive) {
			// Remove from owned collections
			collections = collections.filter((collection) => collection.id !== collectionId);
			// Add to archived collections
			archivedCollections = [...archivedCollections, { ...collectionToArchive, is_archived: true }];
		}
	}

	function unarchiveCollection(event: CustomEvent<string>) {
		const collectionId = event.detail;
		// Find the collection in archived collections
		const collectionToUnarchive = archivedCollections.find(
			(collection) => collection.id === collectionId
		);

		if (collectionToUnarchive) {
			// Remove from archived collections
			archivedCollections = archivedCollections.filter(
				(collection) => collection.id !== collectionId
			);
			// Add to owned collections
			collections = [...collections, { ...collectionToUnarchive, is_archived: false }];
		}
	}

	// An edit updates its card in whichever tab holds it (owned, shared or archived) and stays
	// here; only a new collection opens on its own page (T10).
	function saveOrCreate(event: CustomEvent<SlimCollection>) {
		const saved = event.detail;
		const holds = (list: SlimCollection[]) => list.some((collection) => collection.id === saved.id);
		const update = (list: SlimCollection[]) =>
			list.map((collection) =>
				collection.id === saved.id ? { ...collection, ...saved } : collection
			);
		isShowingCollectionModal = false;
		if (
			collectionToEdit?.id === saved.id ||
			holds(collections) ||
			holds(sharedCollections) ||
			holds(archivedCollections)
		) {
			collections = update(collections);
			sharedCollections = update(sharedCollections);
			archivedCollections = update(archivedCollections);
			return;
		}
		collections = [saved, ...collections];
		void goto(`/collections/${saved.id}`);
	}

	function duplicateCollectionInList(event: CustomEvent<SlimCollection | Collection>) {
		const duplicatedCollection = event.detail as SlimCollection;

		collections = [
			duplicatedCollection,
			...collections.filter((collection) => collection.id !== duplicatedCollection.id)
		];

		archivedCollections = archivedCollections.filter(
			(collection) => collection.id !== duplicatedCollection.id
		);

		activeView = 'owned';
	}

	function editCollection(event: CustomEvent<SlimCollection>) {
		collectionToEdit = event.detail;
		isShowingCollectionModal = true;
	}

	// Links elsewhere (the dashboard's "New trip") open the create form here with ?new=1.
	$effect(() => {
		if (page.url.searchParams.get('new') !== '1') return;
		untrack(() => {
			collectionToEdit = null;
			newType = 'trip';
			isShowingCollectionModal = true;
		});
		const url = new URL(page.url.href);
		url.searchParams.delete('new');
		void goto(`${url.pathname}${url.search}`, { replace: true, reset: false });
	});

	let isShowingConfirmLeaveModal: boolean = $state(false);
	let collectionIdToLeave: string | null = $state(null);

	// Called once the leave dialog has removed the person from the trip.
	function collectionLeft(id: string) {
		sharedCollections = sharedCollections.filter((collection) => collection.id !== id);
		collections = collections.filter((collection) => collection.id !== id);
	}

	function saveEdit(event: CustomEvent<SlimCollection>) {
		collections = collections.map((adventure) => {
			if (adventure.id === event.detail.id) {
				return event.detail;
			}
			return adventure;
		});
		isShowingCollectionModal = false;
	}

	function openCreateForm() {
		collectionToEdit = null;
		newType = 'folder';
		isShowingCollectionModal = true;
	}

	// Invite functions
	async function acceptInvite(invite: CollectionInvite) {
		let accepted = false;
		try {
			const res = await fetch(`/api/collections/${invite.collection}/invitation/accept/`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				}
			});

			if (res.ok) {
				// The answer is the collection just joined, as a card.
				invites = invites.filter((i) => i.id !== invite.id);
				addToast('success', `${$t('invites.accepted')} "${invite.name}"`);
				accepted = true;
			} else {
				const error = await res.json().catch(() => null);
				addToast('error', apiErrorMessage(error, $t('invites.accept_failed')));
			}
		} catch (error) {
			addToast('error', $t('invites.accept_failed'));
		}
		// Outside the try: a failed navigation is not a failed accept.
		if (accepted) await goto(`/collections/${invite.collection}`);
	}

	async function declineInvite(invite: CollectionInvite) {
		try {
			const res = await fetch(`/api/collections/${invite.collection}/invitation/decline/`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				}
			});

			if (res.ok) {
				// Remove invite from list
				invites = invites.filter((i) => i.id !== invite.id);
				addToast('success', `${$t('invites.declined')} "${invite.name}"`);
			} else {
				const error = await res.json().catch(() => null);
				addToast('error', apiErrorMessage(error, $t('invites.decline_failed')));
			}
		} catch (error) {
			addToast('error', $t('invites.decline_failed'));
		}
	}
</script>

<svelte:head>
	<meta name="description" content="View your adventure collections." />
</svelte:head>

{#if isShowingConfirmLeaveModal && collectionIdToLeave}
	<LeaveCollectionDialog
		collectionId={collectionIdToLeave}
		kind={[...collections, ...sharedCollections].find((c) => c.id === collectionIdToLeave)?.type ??
			'folder'}
		onclose={() => (isShowingConfirmLeaveModal = false)}
		onleft={collectionLeft}
	/>
{/if}

{#if isShowingCollectionModal}
	<CollectionModal
		{collectionToEdit}
		initialType={newType}
		on:close={() => (isShowingCollectionModal = false)}
		on:saveEdit
		on:save={saveOrCreate}
	/>
{/if}

{#if isImportOpen}
	<ImportCollectionDialog
		onClose={() => (isImportOpen = false)}
		onImported={async () => {
			isImportOpen = false;
			addToast('success', $t('adventures.import_success'));
			await refreshAll();
		}}
	/>
{/if}

<ListPage
	title={$t('navbar.collections')}
	icon={CollectionIcon}
	{filters}
	filterCount={activeFilterCount}
	resultCount={currentCount}
	onClearFilters={clearFilters}
	add={activeView === 'owned'
		? { label: $t('collection.create_new_collection'), onclick: openCreateForm }
		: undefined}
>
	{#snippet actions()}
		<button
			type="button"
			class="btn btn-outline btn-sm bg-base-100"
			onclick={() => (isImportOpen = true)}
		>
			<Upload class="h-5 w-5" />
			{$t('adventures.import')}
		</button>
	{/snippet}
	{#snippet controls()}
		<Tabs
			label={$t('navbar.collections')}
			tabs={[
				{
					id: 'owned',
					label: $t('adventures.my_collections'),
					icon: CollectionIcon,
					count
				},
				{
					id: 'shared',
					label: $t('share.shared'),
					icon: Share,
					count: sharedCollections.length
				},
				{
					id: 'archived',
					label: $t('adventures.archived'),
					icon: Archive,
					count: archivedCollections.length
				},
				{ id: 'invites', label: $t('invites.title'), icon: MailIcon, count: invites.length }
			]}
			value={activeView}
			onChange={(view) => (activeView = view as typeof activeView)}
		/>
	{/snippet}

	{#if activeView === 'invites'}
		{#if invites.length === 0}
			<EmptyState
				icon={MailIcon}
				title={$t('invites.no_invites')}
				text={$t('invites.no_invites_desc')}
			/>
		{:else}
			<div class="space-y-4">
				{#each invites as invite}
					<div
						class="card bg-base-100 shadow-lg border border-base-300 hover:shadow-xl transition-shadow"
					>
						<div class="card-body p-6">
							<div class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
								<div class="flex min-w-0 items-start gap-3">
									<div class="p-2 bg-primary/10 rounded-lg">
										<CollectionIcon class="w-5 h-5 text-primary" />
									</div>
									<div class="min-w-0">
										<h3 class="font-semibold text-lg wrap-break-word">
											{invite.name}
										</h3>
										<p class="text-xs text-base-content/70">
											{$t('invites.invited_on')}
											{formatLocalDate(invite.created_at, dateFormat)}
											{$t('invites.by')}
											{invite.collection_owner_username || ''}
											({invite.collection_user_first_name || ''}
											{invite.collection_user_last_name || ''})
										</p>
										<span class="badge badge-outline badge-sm mt-1">
											{$t(`share.role_chip_${invite.role ?? 'editor'}`)}
										</span>
									</div>
								</div>
								<div class="flex shrink-0 flex-col gap-2 sm:flex-row">
									<button
										class="btn btn-success sm:btn-sm gap-2"
										onclick={() => acceptInvite(invite)}
									>
										<CheckIcon class="w-4 h-4" />
										{$t('invites.accept')}
									</button>
									<button
										class="btn btn-error sm:btn-sm btn-outline gap-2"
										onclick={() => declineInvite(invite)}
									>
										<CloseIcon class="w-4 h-4" />
										{$t('invites.decline')}
									</button>
								</div>
							</div>
						</div>
					</div>
				{/each}
			</div>
		{/if}
	{:else if currentCollections.length === 0}
		{#if activeFilterCount > 0}
			<EmptyState icon={CollectionIcon} title={$t('adventures.no_matches')}>
				<button class="btn btn-primary" onclick={clearFilters}>
					{$t('worldtravel.clear_filters')}
				</button>
			</EmptyState>
		{:else if activeView === 'owned'}
			<EmptyState
				icon={CollectionIcon}
				title={$t('collection.no_collections_yet')}
				text={$t('collection.create_first')}
			>
				<button class="btn btn-primary" onclick={openCreateForm}>
					<Plus class="h-5 w-5" />
					{$t('collection.create_new_collection')}
				</button>
			</EmptyState>
		{:else if activeView === 'shared'}
			<EmptyState
				icon={Share}
				title={$t('collection.no_shared_collections')}
				text={$t('collection.make_sure_public')}
			/>
		{:else}
			<EmptyState
				icon={Archive}
				title={$t('collection.no_archived_collections')}
				text={$t('collection.archived_appear_here')}
			/>
		{/if}
	{:else}
		<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6 xl:grid-cols-3 2xl:grid-cols-4">
			{#each currentCollections as collection (collection.id)}
				<CollectionCard
					{collection}
					on:delete={deleteCollection}
					on:edit={editCollection}
					on:archive={archiveCollection}
					on:unarchive={unarchiveCollection}
					on:duplicate={duplicateCollectionInList}
					user={data.user}
					on:leave={(e) => {
						collectionIdToLeave = e.detail;
						isShowingConfirmLeaveModal = true;
					}}
				/>
			{/each}
		</div>

		<!-- Pagination -->
		{#if activeView === 'owned' && (next || previous)}
			<div class="flex justify-center mt-8">
				<div class="join bg-base-100 shadow-lg rounded-2xl p-2">
					{#each Array.from({ length: totalPages }, (_, i) => i + 1) as page}
						<button
							class="join-item btn btn-sm {currentPage === page ? 'btn-primary' : 'btn-ghost'}"
							onclick={() => goToPage(page)}
						>
							{page}
						</button>
					{/each}
				</div>
			</div>
		{/if}
	{/if}
</ListPage>

{#snippet filters()}
	{#if activeView === 'invites'}
		<p class="text-sm text-base-content/70">{$t('invites.no_filters')}</p>
	{:else}
		{#if activeView === 'owned'}
			<FilterSection title={$t('adventures.type_filter')} icon={CollectionIcon}>
				<SegmentedControl
					label={$t('adventures.type_filter')}
					options={[
						{ value: '', label: $t('adventures.all') },
						{ value: 'folder', label: `📁 ${$t('adventures.folders')}` },
						{ value: 'trip', label: `🧳 ${$t('adventures.trips')}` }
					]}
					value={typeFilter}
					onChange={(value) => updateFilter('type', value)}
				/>
			</FilterSection>
			<FilterSection title={$t('adventures.status_label')} icon={ProgressClock}>
				<select
					class="select w-full"
					aria-label={$t('adventures.status_label')}
					value={statusFilter}
					onchange={(e) => updateFilter('status', e.currentTarget.value)}
				>
					<option value="">{$t('adventures.all')}</option>
					<option value="upcoming">🚀 {$t('adventures.upcoming')}</option>
					<option value="in_progress">🎯 {$t('adventures.in_progress')}</option>
					<option value="completed">✓ {$t('adventures.completed')}</option>
				</select>
			</FilterSection>
		{/if}
		<FilterSection title={$t('adventures.sort')} icon={Sort}>
			<select
				class="select w-full"
				aria-label={$t('adventures.order_by')}
				value={orderBy}
				onchange={(e) => updateSort(e.currentTarget.value, orderDirection)}
			>
				<option value="updated_at">{$t('adventures.updated')}</option>
				<option value="start_date">{$t('adventures.start_date')}</option>
				<option value="status">{$t('adventures.status_label')}</option>
				<option value="name">{$t('adventures.name')}</option>
			</select>
			<SegmentedControl
				label={$t('adventures.order_direction')}
				options={[
					{ value: 'asc', label: $t('adventures.ascending') },
					{ value: 'desc', label: $t('adventures.descending') }
				]}
				value={orderDirection}
				onChange={(direction) => updateSort(orderBy, direction)}
			/>
		</FilterSection>
	{/if}
{/snippet}
