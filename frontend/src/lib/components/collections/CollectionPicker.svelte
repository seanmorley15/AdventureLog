<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { page } from '$app/state';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		fetchMembership,
		linkLocationToCollection,
		placementDays,
		type CollectionMembership
	} from '#lib/collection-membership.js';

	import UnlinkPlaceDialog from './UnlinkPlaceDialog.svelte';

	import Collections from '~icons/mdi/folder-multiple';
	import Plus from '~icons/mdi/plus';
	import Search from '~icons/mdi/magnify';
	import Share from '~icons/mdi/share-variant';

	interface Props {
		locationId?: string;
		/**
		 * Several locations at once: checking a collection adds all of them to it. Nothing is taken
		 * out here (use the collection's own Remove), and ``excludeCollectionId`` hides the one they are in.
		 */
		locationIds?: string[];
		excludeCollectionId?: string;
		locationName?: string;
		onchange?: (collectionIds: string[]) => void;
		/**
		 * Several locations: an add finished. `failed` holds those still missing from a collection they
		 * were added to, so the caller can keep them picked.
		 */
		onadded?: (failed: string[]) => void;
		onclose: () => void;
		/** Your uuid, so the unlink dialog says "you" for your own copy. */
		meUuid?: string | null;
		/** Someone other than its owner added the location (see UnlinkPlaceDialog). */
		addedByCollaborator?: boolean;
	}

	let {
		locationId = '',
		locationIds,
		excludeCollectionId,
		locationName = '',
		onchange,
		onadded,
		onclose,
		meUuid = null,
		addedByCollaborator = false
	}: Props = $props();

	let rows: CollectionMembership[] = $state([]);
	let query = $state('');
	let loading = $state(true);
	let failed = $state(false);
	let busy: Record<string, boolean> = $state({});
	let search: ReturnType<typeof setTimeout> | undefined;

	const multi = $derived(Boolean(locationIds));
	const targets = $derived(locationIds ?? [locationId]);

	let linked = $derived(rows.filter((r) => r.is_linked));
	let others = $derived(rows.filter((r) => !r.is_linked));
	let ownOthers = $derived(others.filter((r) => !r.is_shared));
	let sharedOthers = $derived(others.filter((r) => r.is_shared));

	function days(row: CollectionMembership) {
		return placementDays(
			row.placements,
			(n) => $t('itinerary.day_n', { values: { n } }),
			$t('itinerary.trip_wide'),
			$t('itinerary.ideas')
		);
	}

	async function load() {
		loading = true;
		failed = false;
		try {
			if (multi) {
				// What one location can join says nothing about the rest: ask for each, and a collection
				// is open to all of them only when it is open to every one.
				const all = await Promise.all(targets.map((id) => fetchMembership(id, query.trim())));
				const byId = all.map((list) => new Map(list.map((r) => [r.id, r])));
				rows = all[0]
					.filter((r) => r.id !== excludeCollectionId && byId.every((m) => m.has(r.id)))
					.map((r) => {
						const each = byId.map((m) => m.get(r.id)!);
						return {
							...r,
							is_linked: each.every((x) => x.is_linked),
							can_link: each.every((x) => x.can_link),
							placements: []
						};
					});
			} else {
				rows = await fetchMembership(targets[0], query.trim());
			}
		} catch {
			failed = true;
		} finally {
			loading = false;
		}
	}

	function onSearch() {
		clearTimeout(search);
		search = setTimeout(load, 250);
	}

	onMount(() => {
		load();
		return () => clearTimeout(search);
	});

	function emit() {
		onchange?.(rows.filter((r) => r.is_linked).map((r) => r.id));
	}

	// The linked row being taken out. The dialog asks the server what that would change first.
	let removing: CollectionMembership | null = $state(null);

	function unlinked(row: CollectionMembership, undo?: ToastAction) {
		row.is_linked = false;
		row.placements = [];
		addToast('success', $t('adventures.collection_remove_location_success'), undefined, undo);
		emit();
	}

	function relinked(row: CollectionMembership) {
		row.is_linked = true;
		emit();
	}

	/** By collection: the targets that did not go in at the last try. */
	const notAdded = new Map<string, string[]>();

	/** Add every target to a collection, carrying on past failures. Says what happened; true when all went in. */
	async function linkAll(collectionId: string, name: string): Promise<boolean> {
		const failed: string[] = [];
		let firstError: unknown = null;
		for (const id of targets) {
			const change = await linkLocationToCollection(id, collectionId);
			if (change.ok) continue;
			failed.push(id);
			firstError ??= change.error;
		}
		notAdded.set(collectionId, failed);
		onadded?.([...new Set([...notAdded.values()].flat())]);
		const added = targets.length - failed.length;
		if (failed.length === 0) {
			addToast(
				'info',
				$t('collection.n_locations_added_to', { values: { count: targets.length, name } })
			);
			return true;
		}
		addToast(
			'error',
			added === 0
				? apiErrorMessage(firstError, $t('adventures.collection_link_location_error'))
				: $t('collection.n_locations_partly_added', {
						values: { added, count: targets.length, name }
					})
		);
		return false;
	}

	async function toggleMulti(row: CollectionMembership) {
		if (busy[row.id] || row.is_linked) return;
		busy[row.id] = true;
		if (await linkAll(row.id, row.name)) {
			row.is_linked = true;
			emit();
		}
		busy[row.id] = false;
	}

	async function toggle(row: CollectionMembership) {
		if (multi) return toggleMulti(row);
		if (busy[row.id]) return;
		if (row.is_linked) {
			// One removal at a time: while the dialog checks one, its row spins and the others wait.
			if (!removing) removing = row;
			return;
		}
		busy[row.id] = true;
		const wasPlacements = row.placements;
		const change = await linkLocationToCollection(locationId, row.id);
		if (!change.ok) {
			addToast(
				'error',
				apiErrorMessage(change.error, $t('adventures.collection_link_location_error'))
			);
			row.placements = wasPlacements;
		} else {
			row.is_linked = true;
			addToast('success', $t('adventures.collection_link_location_success'));
			emit();
		}
		busy[row.id] = false;
	}

	let creating = $state(false);
	/** The name being typed for a new collection, or null while that form is closed. */
	let newName: string | null = $state(null);
	const focusHere = (node: HTMLElement) => node.focus();

	/** Starts with what was searched for, unless a collection already has that name. */
	function openCreate() {
		const typed = query.trim();
		const taken = rows.some((r) => r.name.trim().toLowerCase() === typed.toLowerCase());
		newName = taken ? '' : typed;
	}

	/** Escape in the form closes the form, not the dialog. */
	function createEscape(event: KeyboardEvent) {
		if (event.key !== 'Escape' || creating) return;
		event.preventDefault();
		event.stopPropagation();
		newName = null;
	}

	async function createAndLink(event: SubmitEvent) {
		event.preventDefault();
		const name = (newName ?? '').trim();
		if (creating || !name) return;
		creating = true;
		try {
			const res = await fetch('/api/collections/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ name, type: 'folder' })
			});
			if (!res.ok) {
				addToast('error', $t('collection.error_creating_collection'));
				return;
			}
			const made = await res.json();
			if (multi) {
				await linkAll(made.id, name);
			} else {
				const change = await linkLocationToCollection(locationId, made.id);
				if (!change.ok) {
					addToast(
						'error',
						apiErrorMessage(change.error, $t('adventures.collection_link_location_error'))
					);
				} else {
					addToast('success', $t('collection.collection_created'));
				}
			}
			newName = null;
			query = '';
			await load();
			emit();
		} catch {
			addToast('error', $t('collection.error_creating_collection'));
		} finally {
			creating = false;
		}
	}

	function dates(row: CollectionMembership) {
		if (!row.start_date) return '';
		const pref = dateFormatFromUser(page.data.user);
		const fmt = (d: string) => formatDisplayDate(d, pref);
		return row.end_date ? `${fmt(row.start_date)} – ${fmt(row.end_date)}` : fmt(row.start_date);
	}
</script>

{#snippet rowItem(row: CollectionMembership)}
	{@const disabled = row.is_linked ? multi || !row.can_unlink : !row.can_link}
	<!-- One removal at a time: while one is being checked, the other linked rows wait. -->
	{@const waiting = row.is_linked && removing !== null && removing.id !== row.id}
	<li>
		<label
			class="flex items-start gap-3 rounded-lg px-3 py-2 hover:bg-base-200"
			class:opacity-50={disabled || waiting}
			class:cursor-not-allowed={disabled || waiting}
			class:cursor-pointer={!disabled && !waiting}
			title={disabled && !(multi && row.is_linked)
				? $t('collection.no_permission_membership')
				: undefined}
		>
			{#if busy[row.id] || removing?.id === row.id}
				<span
					class="loading loading-spinner loading-sm mt-0.5"
					role="status"
					aria-label={$t('collection.removing_named', { values: { name: row.name } })}
				></span>
			{:else}
				<input
					type="checkbox"
					class="checkbox checkbox-primary checkbox-sm mt-1"
					checked={row.is_linked}
					disabled={disabled || waiting}
					onchange={() => toggle(row)}
				/>
			{/if}
			<span class="min-w-0 flex-1">
				<span class="flex items-center gap-2">
					<span class="truncate font-medium">{row.name}</span>
					{#if row.is_shared}
						<span class="badge badge-warning badge-sm gap-1">
							<Share class="h-3 w-3" />
							{row.owner_name}
						</span>
					{/if}
				</span>
				{#if dates(row)}
					<span class="block text-xs text-base-content/70">{dates(row)}</span>
				{/if}
				{#if row.is_linked && row.placements.length > 0}
					<span class="block text-xs text-info">
						{$t('collection.on_plan')} · {days(row)}
					</span>
				{/if}
			</span>
		</label>
	</li>
{/snippet}

{#snippet section(title: string, items: CollectionMembership[])}
	{#if items.length > 0}
		<div class="mb-4">
			<h3 class="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-base-content/70">
				{title}
				<span class="badge badge-ghost badge-xs ml-1">{items.length}</span>
			</h3>
			<ul>
				{#each items as row (row.id)}
					{@render rowItem(row)}
				{/each}
			</ul>
		</div>
	{/if}
{/snippet}

<AppDialog
	icon={Collections}
	title={multi ? $t('adventures.add_to_collection') : $t('collection.manage_collections')}
	subtitle={locationName}
	onClose={onclose}
>
	{#snippet toolbar()}
		{#if !multi}
			<p class="mb-3 text-sm text-base-content/70">
				{$t('collection.in_n_collections', { values: { count: linked.length } })}
			</p>
		{/if}
		<label class="input w-full">
			<Search class="h-4 w-4 opacity-60" />
			<input
				type="search"
				placeholder={$t('navbar.search')}
				bind:value={query}
				oninput={onSearch}
			/>
		</label>
	{/snippet}

	{#if loading && rows.length === 0}
		<div class="flex justify-center py-12">
			<span class="loading loading-spinner loading-lg text-primary"></span>
		</div>
	{:else if failed}
		<p class="py-10 text-center text-error">
			{$t('adventures.collection_link_location_error')}
		</p>
	{:else if rows.length === 0}
		<p class="py-10 text-center text-base-content/70">
			{query
				? $t('collection.try_different_search')
				: $t('adventures.no_collections_to_add_location')}
		</p>
	{:else}
		{@render section($t('collection.in_these_collections'), linked)}
		{@render section($t('adventures.my_collections'), ownOthers)}
		{@render section($t('navbar.shared_with_me'), sharedOthers)}
	{/if}

	<!-- The last row, kept in sight however long the list is. -->
	<div
		class="sticky -bottom-4 z-10 -mx-4 -mb-4 border-t border-base-300 bg-base-100 px-4 py-3 sm:-bottom-5 sm:-mx-6 sm:-mb-5 sm:px-6"
	>
		{#if newName === null}
			<button
				type="button"
				class="btn btn-ghost w-full justify-start gap-3 px-3 text-primary"
				onclick={openCreate}
			>
				<Plus class="h-5 w-5" />
				{$t('collection.new_collection')}
			</button>
		{:else}
			<form class="flex flex-wrap gap-2" onsubmit={createAndLink}>
				<input
					type="text"
					class="input min-w-32 flex-1"
					aria-label={$t('collection.new_collection_name')}
					placeholder={$t('collection.new_collection_name')}
					maxlength="200"
					bind:value={newName}
					disabled={creating}
					onkeydown={createEscape}
					{@attach focusHere}
				/>
				<button
					type="button"
					class="btn btn-outline"
					disabled={creating}
					onclick={() => (newName = null)}
				>
					{$t('adventures.cancel')}
				</button>
				<button type="submit" class="btn btn-primary" disabled={creating || !newName.trim()}>
					{#if creating}<span class="loading loading-spinner loading-xs"></span>{/if}
					{$t('collection.create')}
				</button>
			</form>
		{/if}
	</div>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-primary" onclick={close}>{$t('adventures.done')}</button>
	{/snippet}
</AppDialog>

{#if removing}
	{@const row = removing}
	{#key row.id}
		<UnlinkPlaceDialog
			{locationId}
			collectionId={row.id}
			collectionName={row.name}
			{meUuid}
			{addedByCollaborator}
			onunlinked={(_removed, undo) => unlinked(row, undo)}
			onrelinked={() => relinked(row)}
			onclose={() => (removing = null)}
		/>
	{/key}
{/if}
