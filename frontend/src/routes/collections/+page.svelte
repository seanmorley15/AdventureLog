<script lang="ts">
	import { apiErrorMessage } from '#lib/api/index.js';

	import { enhance } from '$app/forms';
	import { jobErrorMessage, waitForJob } from '#lib/jobs.js';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import CollectionCard from '#lib/components/cards/CollectionCard.svelte';
	import CollectionModal from '#lib/components/collections/CollectionModal.svelte';
	import type { Collection, CollectionInvite, SlimCollection } from '#lib/types.js';
	import { t } from 'svelte-i18n';

	import Plus from '~icons/mdi/plus';
	import Filter from '~icons/mdi/filter-variant';
	import Sort from '~icons/mdi/sort';
	import Archive from '~icons/mdi/archive';
	import Share from '~icons/mdi/share-variant';
	import CollectionIcon from '~icons/mdi/folder-multiple';
	import MailIcon from '~icons/mdi/email';
	import CheckIcon from '~icons/mdi/check';
	import CloseIcon from '~icons/mdi/close';
	import { addToast } from '#lib/toasts.js';
	import LeaveCollectionDialog from '#lib/components/collections/LeaveCollectionDialog.svelte';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';

	interface Props {
		data: any;
	}

	let { data }: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(data.user));

	let collections: SlimCollection[] = $state<SlimCollection[]>([]);
	let sharedCollections: SlimCollection[] = $state<SlimCollection[]>([]);
	let archivedCollections: SlimCollection[] = $state<SlimCollection[]>([]);

	let newType: string = $state('');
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

	let sidebarOpen = $state(false);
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
	let hasActiveFilters = $derived(
		activeView === 'owned' && (typeFilter !== '' || statusFilter !== '')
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

	let importInputEl: HTMLInputElement | null = $state(null);
	let importFormEl: HTMLFormElement | null = $state(null);
	let isImporting: boolean = $state(false);
	let linkExistingPlaces: boolean = $state(true);

	function triggerImport() {
		importInputEl?.click();
	}

	async function handleImportFileChange(event: Event) {
		const target = event.currentTarget as HTMLInputElement;
		const file = target.files && target.files[0];
		if (!file) return;
		isImporting = true;
		// Submit the hidden form to server action
		importFormEl?.requestSubmit();
	}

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
			newType = 'visited';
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

	function toggleSidebar() {
		sidebarOpen = !sidebarOpen;
	}

	function switchView(view: 'owned' | 'shared' | 'archived' | 'invites') {
		activeView = view;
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

	function formatDate(dateString: string): string {
		return formatDisplayDate(dateString, dateFormat);
	}
</script>

<svelte:head>
	<title>Collections</title>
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
		on:close={() => (isShowingCollectionModal = false)}
		on:saveEdit
		on:save={saveOrCreate}
	/>
{/if}

<!-- Import progress modal -->
{#if isImporting}
	<dialog id="import_modal" class="modal modal-open">
		<div class="modal-box">
			<h3 class="font-bold text-lg">{$t('adventures.importing') || 'Importing collection...'}</h3>
			<div class="mt-4 flex items-center gap-3">
				<span class="loading loading-dots loading-md"></span>
				<span class="text-sm text-base-content/70"
					>{$t('adventures.in_progress') || 'In progress'}</span
				>
			</div>
		</div>
	</dialog>
{/if}

<div class="min-h-screen bg-gradient-to-br from-base-200 via-base-100 to-base-200">
	<div class="drawer lg:drawer-open">
		<input id="my-drawer" type="checkbox" class="drawer-toggle" bind:checked={sidebarOpen} />

		<div class="drawer-content">
			<!-- Header Section -->
			<div class="sticky top-0 z-40 bg-base-100/80 backdrop-blur-lg border-b border-base-300">
				<div class="container mx-auto px-6 py-4">
					<div class="flex flex-wrap gap-2 items-center justify-between">
						<div class="flex items-center gap-4">
							<button class="btn btn-ghost btn-square lg:hidden" onclick={toggleSidebar}>
								<Filter class="w-5 h-5" />
							</button>
							<div class="flex items-center gap-3">
								<div class="p-2 bg-primary/10 rounded-xl">
									<CollectionIcon class="w-8 h-8 text-primary" />
								</div>
								<div>
									<h1 class="text-3xl font-bold bg-clip-text text-primary">
										{activeView === 'invites'
											? $t('invites.title')
											: activeView === 'shared'
												? $t('collection.shared_collections')
												: activeView === 'archived'
													? $t('adventures.archived_collections')
													: $t('adventures.my_collections')}
									</h1>
									<p class="text-sm text-base-content/60">
										{currentCount}
										{activeView === 'owned'
											? $t('navbar.collections')
											: activeView === 'shared'
												? $t('collection.shared_collections')
												: activeView === 'archived'
													? $t('adventures.archived_collections')
													: $t('invites.pending_invites')}
									</p>
								</div>
							</div>
						</div>

						<!-- View Toggle -->
						<div class="tabs tabs-box bg-base-200">
							<button
								class="tab gap-2 {activeView === 'owned' ? 'tab-active' : ''}"
								onclick={() => switchView('owned')}
							>
								<CollectionIcon class="w-4 h-4" />
								<span class="hidden sm:inline">{$t('adventures.my_collections')}</span>
								<div
									class="badge badge-sm {activeView === 'owned' ? 'badge-primary' : 'badge-ghost'}"
								>
									{collections.length}
								</div>
							</button>
							<button
								class="tab gap-2 {activeView === 'shared' ? 'tab-active' : ''}"
								onclick={() => switchView('shared')}
							>
								<Share class="w-4 h-4" />
								<span class="hidden sm:inline">{$t('share.shared')}</span>
								<div
									class="badge badge-sm {activeView === 'shared' ? 'badge-primary' : 'badge-ghost'}"
								>
									{sharedCollections.length}
								</div>
							</button>
							<button
								class="tab gap-2 {activeView === 'archived' ? 'tab-active' : ''}"
								onclick={() => switchView('archived')}
							>
								<Archive class="w-4 h-4" />
								<span class="hidden sm:inline">{$t('adventures.archived')}</span>
								<div
									class="badge badge-sm {activeView === 'archived'
										? 'badge-primary'
										: 'badge-ghost'}"
								>
									{archivedCollections.length}
								</div>
							</button>
							<button
								class="tab gap-2 {activeView === 'invites' ? 'tab-active' : ''}"
								onclick={() => switchView('invites')}
							>
								<div class="indicator">
									<MailIcon class="w-4 h-4" />
									{#if invites.length > 0}
										<span class="indicator-item badge badge-xs badge-error"></span>
									{/if}
								</div>
								<span class="hidden sm:inline">{$t('invites.title')}</span>
								<div
									class="badge badge-sm {activeView === 'invites'
										? 'badge-primary'
										: invites.length > 0
											? 'badge-error'
											: 'badge-ghost'}"
								>
									{invites.length}
								</div>
							</button>
						</div>
					</div>
				</div>
			</div>

			<!-- Main Content -->
			<div class="container mx-auto px-6 py-8">
				{#if activeView === 'invites'}
					<!-- Invites Content -->
					{#if invites.length === 0}
						<div class="flex flex-col items-center justify-center py-16">
							<div class="p-6 bg-base-200/50 rounded-2xl mb-6">
								<MailIcon class="w-16 h-16 text-base-content/30" />
							</div>
							<h3 class="text-xl font-semibold text-base-content/70 mb-2">
								{$t('invites.no_invites')}
							</h3>
							<p class="text-base-content/50 text-center max-w-md">
								{$t('invites.no_invites_desc')}
							</p>
						</div>
					{:else}
						<div class="space-y-4">
							{#each invites as invite}
								<div
									class="card bg-base-100 shadow-lg border border-base-300 hover:shadow-xl transition-shadow"
								>
									<div class="card-body p-6">
										<div class="flex items-start justify-between">
											<div class="flex-1">
												<div class="flex items-center gap-3 mb-2">
													<div class="p-2 bg-primary/10 rounded-lg">
														<CollectionIcon class="w-5 h-5 text-primary" />
													</div>
													<div>
														<h3 class="font-semibold text-lg">
															{invite.name}
														</h3>
														<p class="text-xs text-base-content/50">
															{$t('invites.invited_on')}
															{formatDate(invite.created_at)}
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
											</div>
											<div class="flex gap-2 ml-4">
												<button
													class="btn btn-success btn-sm gap-2"
													onclick={() => acceptInvite(invite)}
												>
													<CheckIcon class="w-4 h-4" />
													{$t('invites.accept')}
												</button>
												<button
													class="btn btn-error btn-sm btn-outline gap-2"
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
					<!-- Empty State for Collections -->
					<div class="flex flex-col items-center justify-center py-16">
						<div class="p-6 bg-base-200/50 rounded-2xl mb-6">
							{#if activeView === 'owned'}
								<CollectionIcon class="w-16 h-16 text-base-content/30" />
							{:else if activeView === 'shared'}
								<Share class="w-16 h-16 text-base-content/30" />
							{:else}
								<Archive class="w-16 h-16 text-base-content/30" />
							{/if}
						</div>
						{#if hasActiveFilters}
							<h3 class="text-xl font-semibold text-base-content/70 mb-2">
								{$t('adventures.no_matches')}
							</h3>
							<button class="btn btn-primary btn-wide mt-6 gap-2" onclick={clearFilters}>
								{$t('worldtravel.clear_filters')}
							</button>
						{:else}
							<h3 class="text-xl font-semibold text-base-content/70 mb-2">
								{activeView === 'owned'
									? $t('collection.no_collections_yet')
									: activeView === 'shared'
										? $t('collection.no_shared_collections')
										: $t('collection.no_archived_collections')}
							</h3>
							<p class="text-base-content/50 text-center max-w-md">
								{activeView === 'owned'
									? $t('collection.create_first')
									: activeView === 'shared'
										? $t('collection.make_sure_public')
										: $t('collection.archived_appear_here')}
							</p>
							{#if activeView === 'owned'}
								<button
									class="btn btn-primary btn-wide mt-6 gap-2"
									onclick={() => {
										collectionToEdit = null;
										isShowingCollectionModal = true;
										newType = 'visited';
									}}
								>
									<Plus class="w-5 h-5" />
									{$t('collection.create')}
								</button>
							{/if}
						{/if}
					</div>
				{:else}
					<!-- Collections Grid -->
					<div
						class="grid grid-cols-1 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-6"
					>
						{#each currentCollections as collection (collection.id)}
							<CollectionCard
								type=""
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
						<div class="flex justify-center mt-12">
							<div class="join bg-base-100 shadow-lg rounded-2xl p-2">
								{#each Array.from({ length: totalPages }, (_, i) => i + 1) as page}
									<button
										class="join-item btn btn-sm {currentPage === page
											? 'btn-primary'
											: 'btn-ghost'}"
										onclick={() => goToPage(page)}
									>
										{page}
									</button>
								{/each}
							</div>
						</div>
					{/if}
				{/if}
			</div>
		</div>

		<!-- Sidebar -->
		<div class="drawer-side z-50">
			<label for="my-drawer" class="drawer-overlay"></label>
			<div class="w-80 min-h-full bg-base-100 shadow-2xl">
				<div class="p-6">
					<!-- Sidebar Header -->
					<div class="flex items-center gap-3 mb-8">
						<div class="p-2 bg-primary/10 rounded-lg">
							<Sort class="w-6 h-6 text-primary" />
						</div>
						<h2 class="text-xl font-bold">{$t('adventures.filters_and_sort')}</h2>
					</div>

					<!-- Only show sort options for collection views, not invites -->
					{#if activeView !== 'invites'}
						<!-- Type filter -->
						<div class="card bg-base-200/50 p-4 mb-4">
							<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
								<Filter class="w-5 h-5" />
								{$t('adventures.type_filter')}
							</h3>

							<div class="flex flex-col">
								<label class="filter-option">
									<input
										type="radio"
										name="type_filter"
										class="radio radio-primary"
										checked={typeFilter === ''}
										onchange={() => updateFilter('type', '')}
									/>
									<span class="text-sm leading-snug min-w-0">{$t('adventures.all')}</span>
								</label>
								<label class="filter-option">
									<input
										type="radio"
										name="type_filter"
										class="radio radio-primary"
										checked={typeFilter === 'folder'}
										onchange={() => updateFilter('type', 'folder')}
									/>
									<span class="text-sm leading-snug min-w-0">📁 {$t('adventures.folders')}</span>
								</label>
								<label class="filter-option">
									<input
										type="radio"
										name="type_filter"
										class="radio radio-primary"
										checked={typeFilter === 'trip'}
										onchange={() => updateFilter('type', 'trip')}
									/>
									<span class="text-sm leading-snug min-w-0">🧳 {$t('adventures.trips')}</span>
								</label>
							</div>
						</div>

						<!-- Status filter -->
						<div class="card bg-base-200/50 p-4 mb-4">
							<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
								<Filter class="w-5 h-5" />
								{$t('adventures.status_label')}
							</h3>

							<div class="flex flex-col">
								<label class="filter-option">
									<input
										type="radio"
										name="status_filter"
										class="radio radio-primary"
										checked={statusFilter === ''}
										onchange={() => updateFilter('status', '')}
									/>
									<span class="text-sm leading-snug min-w-0">{$t('adventures.all')}</span>
								</label>
								<label class="filter-option">
									<input
										type="radio"
										name="status_filter"
										class="radio radio-primary"
										checked={statusFilter === 'upcoming'}
										onchange={() => updateFilter('status', 'upcoming')}
									/>
									<span class="text-sm leading-snug min-w-0">🚀 {$t('adventures.upcoming')}</span>
								</label>
								<label class="filter-option">
									<input
										type="radio"
										name="status_filter"
										class="radio radio-primary"
										checked={statusFilter === 'in_progress'}
										onchange={() => updateFilter('status', 'in_progress')}
									/>
									<span class="text-sm leading-snug min-w-0">🎯 {$t('adventures.in_progress')}</span
									>
								</label>
								<label class="filter-option">
									<input
										type="radio"
										name="status_filter"
										class="radio radio-primary"
										checked={statusFilter === 'completed'}
										onchange={() => updateFilter('status', 'completed')}
									/>
									<span class="text-sm leading-snug min-w-0">✓ {$t('adventures.completed')}</span>
								</label>
							</div>
						</div>

						<!-- Sort Form - Updated to use URL navigation -->
						<div class="card bg-base-200/50 p-4">
							<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
								<Sort class="w-5 h-5" />
								{$t(`adventures.sort`)}
							</h3>

							<div class="space-y-4">
								<div>
									<p class="text-sm font-medium mb-2">{$t(`adventures.order_direction`)}</p>
									<div class="join w-full">
										<button
											class="join-item btn btn-sm flex-1 {orderDirection === 'asc'
												? 'btn-primary shadow-md'
												: 'btn-ghost text-base-content/60'}"
											onclick={() => updateSort(orderBy, 'asc')}
										>
											{$t(`adventures.ascending`)}
										</button>
										<button
											class="join-item btn btn-sm flex-1 {orderDirection === 'desc'
												? 'btn-primary shadow-md'
												: 'btn-ghost text-base-content/60'}"
											onclick={() => updateSort(orderBy, 'desc')}
										>
											{$t(`adventures.descending`)}
										</button>
									</div>
								</div>

								<div>
									<p class="text-sm font-medium mb-2">{$t('adventures.order_by')}</p>
									<div class="flex flex-col">
										<label class="filter-option">
											<input
												type="radio"
												name="order_by_radio"
												class="radio radio-primary"
												checked={orderBy === 'updated_at'}
												onchange={() => updateSort('updated_at', orderDirection)}
											/>
											<span class="text-sm leading-snug min-w-0">{$t('adventures.updated')}</span>
										</label>
										<label class="filter-option">
											<input
												type="radio"
												name="order_by_radio"
												class="radio radio-primary"
												checked={orderBy === 'start_date'}
												onchange={() => updateSort('start_date', orderDirection)}
											/>
											<span class="text-sm leading-snug min-w-0">{$t('adventures.start_date')}</span
											>
										</label>
										<label class="filter-option">
											<input
												type="radio"
												name="order_by_radio"
												class="radio radio-primary"
												checked={orderBy === 'status'}
												onchange={() => updateSort('status', orderDirection)}
											/>
											<span class="text-sm leading-snug min-w-0"
												>{$t('adventures.status_label')}</span
											>
										</label>
										<label class="filter-option">
											<input
												type="radio"
												name="order_by_radio"
												class="radio radio-primary"
												checked={orderBy === 'name'}
												onchange={() => updateSort('name', orderDirection)}
											/>
											<span class="text-sm leading-snug min-w-0">{$t('adventures.name')}</span>
										</label>
									</div>
								</div>
							</div>
						</div>
					{/if}
				</div>
			</div>
		</div>
	</div>

	<!-- Floating Action Button -->
	{#if activeView === 'owned'}
		<div class="fixed bottom-6 right-6 z-50">
			<div class="dropdown dropdown-top dropdown-end">
				<div
					tabindex="0"
					role="button"
					aria-haspopup="menu"
					aria-label={$t('adventures.create_new')}
					class="btn btn-primary btn-circle w-16 h-16 shadow-2xl hover:shadow-primary/25 transition-all duration-200"
				>
					<Plus class="w-8 h-8" />
				</div>
				<ul
					tabindex="-1"
					class="dropdown-content z-[1] menu p-4 shadow-2xl bg-base-100 rounded-2xl w-64 border border-base-300"
				>
					<div class="text-center mb-4">
						<h3 class="font-bold text-lg">{$t(`adventures.create_new`)}</h3>
					</div>
					<button
						class="btn btn-primary gap-2 w-full"
						onclick={() => {
							collectionToEdit = null;
							isShowingCollectionModal = true;
							newType = 'visited';
						}}
					>
						<CollectionIcon class="w-5 h-5" />
						{$t(`adventures.collection`)}
					</button>
					<div class="divider my-2"></div>
					<button class="btn btn-neutral gap-2 w-full" onclick={triggerImport}>
						<Archive class="w-5 h-5" />
						{$t('adventures.import_from_file')}
					</button>
					<label
						class="flex items-start gap-3 px-1 cursor-pointer"
						title={$t('adventures.import_link_existing_help')}
					>
						<input
							type="checkbox"
							class="checkbox checkbox-primary checkbox-sm mt-0.5"
							bind:checked={linkExistingPlaces}
						/>
						<span class="text-sm">{$t('adventures.import_link_existing')}</span>
					</label>
					<form
						bind:this={importFormEl}
						method="POST"
						action="?/restoreData"
						enctype="multipart/form-data"
						use:enhance={({}) => {
							return async ({ result }) => {
								// The import runs in a background job: keep the dialog open until it finishes.
								if (result?.type === 'success' && result.data?.jobId) {
									try {
										await waitForJob(result.data.jobId as string);
										isImporting = false;
										addToast('success', $t('adventures.import_success') || 'Imported collection');
										setTimeout(() => {
											window.location.reload();
										}, 1000);
									} catch (e) {
										isImporting = false;
										addToast('error', jobErrorMessage(e, $t('adventures.import_failed')));
									}
									return;
								}
								isImporting = false;
								if (result?.type === 'success') {
									addToast('success', $t('adventures.import_success') || 'Imported collection');
									// Delay refresh by 1 second to let the success state be visible
									setTimeout(() => {
										window.location.reload();
									}, 1000);
								} else if (result?.type === 'failure') {
									addToast('error', $t('adventures.import_failed') || 'Import failed');
								}
							};
						}}
					>
						<input
							type="hidden"
							name="existing_locations"
							value={linkExistingPlaces ? 'link' : 'create'}
						/>
						<input
							bind:this={importInputEl}
							type="file"
							name="file"
							accept=".zip"
							class="hidden"
							onchange={handleImportFileChange}
						/>
					</form>
				</ul>
			</div>
		</div>
	{/if}
</div>
