<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import { fetchMembership, type CollectionMembership } from '#lib/collection-membership.js';
	import CollectionPicker from './CollectionPicker.svelte';
	import UnlinkPlaceDialog from './UnlinkPlaceDialog.svelte';
	import LocationDeleteConfirm from '#lib/components/locations/LocationDeleteConfirm.svelte';
	import Folder from '~icons/mdi/folder-outline';
	import Close from '~icons/mdi/close';
	import Plus from '~icons/mdi/plus';

	interface Props {
		locationId: string;
		locationName?: string;
		/** Shows the add chip and the picker. */
		canManage?: boolean;
		/** Your uuid, so the unlink dialog says "you" for your own copy. */
		meUuid?: string | null;
		/** Someone other than its owner added the location (see UnlinkPlaceDialog). */
		addedByCollaborator?: boolean;
		/** Who owns the location (see UnlinkPlaceDialog). */
		ownerUuid?: string | null;
		/** You may delete the location: the remove dialog offers that too. */
		canDelete?: boolean;
		/** The location was deleted from the remove dialog. */
		ondeleted?: () => void;
		/** The membership request was refused (a guest link has no account for it): show nothing. */
		onunavailable?: () => void;
	}

	let {
		locationId,
		locationName = '',
		canManage = false,
		meUuid = null,
		addedByCollaborator = false,
		ownerUuid = null,
		canDelete = false,
		ondeleted,
		onunavailable
	}: Props = $props();

	let rows: CollectionMembership[] = $state([]);
	let pickerOpen = $state(false);
	let linked = $derived(rows.filter((r) => r.is_linked));

	async function load() {
		try {
			rows = await fetchMembership(locationId);
		} catch (err) {
			rows = [];
			// Only a refusal means this viewer can't see memberships (a guest link);
			// a network blip or server error keeps the row and its Add chip.
			const status = (err as { status?: number } | null)?.status;
			if (status === 401 || status === 403 || status === 404) onunavailable?.();
		}
	}

	onMount(load);

	// The row being taken out. The dialog asks the server what that would change first.
	let removing: CollectionMembership | null = $state(null);

	// Delete location, chosen in the remove dialog instead.
	let deleting = $state(false);

	async function removed(_removed: number, undo?: ToastAction) {
		addToast('success', $t('adventures.collection_remove_location_success'), undefined, undo);
		await load();
	}
</script>

{#if linked.length > 0 || canManage}
	<div class="flex flex-wrap items-center gap-2">
		{#each linked as row (row.id)}
			<span class="badge badge-lg h-auto gap-1 py-1 pe-1 text-start whitespace-normal">
				<Folder class="h-4 w-4 shrink-0" />
				<a href="/collections/{row.id}" class="link link-hover min-w-0 wrap-anywhere">{row.name}</a>
				{#if row.can_unlink}
					<!-- One removal at a time: while the dialog checks one, its chip spins and the others wait. -->
					<button
						type="button"
						class="btn btn-ghost btn-xs btn-circle h-5 min-h-0 w-5"
						aria-label={$t('collection.remove_from_named', { values: { name: row.name } })}
						disabled={removing !== null}
						aria-busy={removing?.id === row.id}
						onclick={() => {
							if (!removing) removing = row;
						}}
					>
						{#if removing?.id === row.id}
							<span class="loading loading-spinner loading-xs"></span>
						{:else}
							<Close class="h-3 w-3" />
						{/if}
					</button>
				{/if}
			</span>
		{/each}
		{#if canManage}
			<button
				type="button"
				class="badge badge-lg badge-outline gap-1"
				onclick={() => (pickerOpen = true)}
			>
				<Plus class="h-4 w-4" />
				{$t('adventures.add_to_collection')}
			</button>
		{/if}
	</div>
{/if}

{#if pickerOpen}
	<CollectionPicker
		{locationId}
		{locationName}
		{meUuid}
		{addedByCollaborator}
		onchange={load}
		onclose={() => (pickerOpen = false)}
	/>
{/if}

{#if removing}
	{#key removing.id}
		<UnlinkPlaceDialog
			{locationId}
			collectionId={removing.id}
			collectionName={removing.name}
			{meUuid}
			{addedByCollaborator}
			{ownerUuid}
			canDelete={canDelete && Boolean(ondeleted)}
			ondelete={() => {
				removing = null;
				deleting = true;
			}}
			onunlinked={removed}
			onrelinked={load}
			onclose={() => (removing = null)}
		/>
	{/key}
{/if}

{#if deleting}
	<LocationDeleteConfirm
		location={{
			id: locationId,
			name: locationName,
			user: ownerUuid ? { uuid: ownerUuid } : null,
			can_delete: canDelete
		}}
		{meUuid}
		ondeleted={() => ondeleted?.()}
		onclose={() => (deleting = false)}
	/>
{/if}
