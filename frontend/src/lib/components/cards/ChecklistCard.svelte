<script lang="ts">
	import { addToast } from '#lib/toasts.js';
	import type { Checklist, Collection, User } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	const dispatch = createEventDispatcher();
	import { t } from 'svelte-i18n';

	import Launch from '~icons/mdi/launch';
	import TrashCan from '~icons/mdi/trash-can';
	import Calendar from '~icons/mdi/calendar';
	import DeleteWarning from '../DeleteWarning.svelte';
	import FileDocumentEdit from '~icons/mdi/file-document-edit';
	import CheckCircle from '~icons/mdi/check-circle';
	import CheckboxBlankCircleOutline from '~icons/mdi/checkbox-blank-circle-outline';
	import CalendarRemove from '~icons/mdi/calendar-remove';
	import Close from '~icons/mdi/close';
	import Globe from '~icons/mdi/globe';
	import type { CollectionItineraryItem } from '#lib/types.js';
	import ChecklistViewDialog from '../ChecklistViewDialog.svelte';
	import Menu from '../shared/Menu.svelte';
	import ClipboardListOutline from '~icons/mdi/clipboard-list-outline';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';

	interface Props {
		checklist: Checklist;
		user?: User | null;
		collection: Collection;
		readOnly?: boolean;
		itineraryItem?: CollectionItineraryItem | null;
	}

	let {
		checklist = $bindable(),
		user = null,
		collection,
		readOnly = false,
		itineraryItem = null
	}: Props = $props();

	let isWarningModalOpen: boolean = $state(false);
	let isDetailsOpen: boolean = $state(false);
	let updatingItemId: string | null = $state(null);

	let canEdit = $derived(
		!readOnly &&
			(checklist.user == user?.uuid ||
				(collection?.audience
					? collection.audience.can_edit
					: collection && user && collection.shared_with?.includes(user.uuid)))
	);

	const dateFormat = $derived(dateFormatFromUser(user));

	let doneCount = $derived(checklist.items.filter((item) => item.is_checked).length);

	const normalizeDateForApi = (date: string | Date | null | undefined): string | null => {
		if (!date) return null;
		if (date instanceof Date && !isNaN(date.getTime())) {
			return date.toISOString().slice(0, 10);
		}
		if (typeof date === 'string') {
			const match = date.match(/^\d{4}-\d{2}-\d{2}/);
			return match ? match[0] : null;
		}
		return null;
	};

	function editChecklist() {
		dispatch('edit', checklist);
	}

	function changeDay() {
		dispatch('changeDay', { type: 'checklist', item: checklist, forcePicker: true });
	}

	async function deleteChecklist() {
		const res = await fetch(`/api/checklists/${checklist.id}`, {
			method: 'DELETE'
		});
		if (res.ok) {
			addToast('success', $t('checklist.checklist_deleted'));
			isWarningModalOpen = false;
			dispatch('delete', checklist.id);
		} else {
			addToast($t('checklist.checklist_delete_error'), 'error');
		}
	}

	async function removeFromItinerary() {
		let itineraryItemId = itineraryItem?.id;
		let res = await fetch(
			`/api/collections/${itineraryItem?.collection}/itinerary-items/${itineraryItemId}/`,
			{
				method: 'DELETE'
			}
		);
		if (res.ok) {
			addToast('success', $t('itinerary.item_remove_success'));
			dispatch('removeFromItinerary', itineraryItem);
		} else {
			addToast('error', $t('itinerary.item_remove_error'));
		}
	}

	async function toggleItemStatus(itemId: string) {
		if (!canEdit || !itemId) return;

		const previousItems = checklist.items.map((item) => ({ ...item }));
		const updatedItems = checklist.items.map((item) =>
			item.id === itemId ? { ...item, is_checked: !item.is_checked } : item
		);
		const dateForApi = normalizeDateForApi(checklist.date);

		updatingItemId = itemId;
		checklist = { ...checklist, items: updatedItems };

		try {
			const res = await fetch(`/api/checklists/${checklist.id}`, {
				method: 'PATCH',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({
					name: checklist.name,
					date: dateForApi,
					items: updatedItems,
					collection: checklist.collection,
					is_public: checklist.is_public
				})
			});

			if (res.ok) {
				const data = await res.json();
				if (data) {
					checklist = data;
					dispatch('update', data);
				}
			} else {
				checklist = { ...checklist, items: previousItems };
				addToast('error', $t('checklist.item_update_failed'));
			}
		} catch (error) {
			checklist = { ...checklist, items: previousItems };
			addToast('error', $t('checklist.item_update_failed'));
			console.error(error);
		} finally {
			updatingItemId = null;
		}
	}
</script>

{#if isWarningModalOpen}
	<DeleteWarning
		title={$t('adventures.delete_checklist')}
		button_text={$t('adventures.delete_checklist')}
		description={$t('adventures.checklist_delete_confirm')}
		is_delete={true}
		on:close={() => (isWarningModalOpen = false)}
		on:confirm={deleteChecklist}
	/>
{/if}

{#if isDetailsOpen}
	<ChecklistViewDialog
		{checklist}
		{user}
		canToggle={Boolean(canEdit)}
		onEdit={canEdit ? () => ((isDetailsOpen = false), editChecklist()) : null}
		onUpdate={(data) => {
			checklist = data;
			dispatch('update', data);
		}}
		onClose={() => (isDetailsOpen = false)}
	/>
{/if}

<div
	class="group card h-full flex flex-col rounded-box border border-base-300 bg-base-100 shadow-sm transition-shadow duration-300 hover:shadow-xl"
	aria-label="checklist-card"
>
	<div class="flex flex-1 flex-col gap-3 p-4">
		<div class="flex items-start gap-3">
			<div
				class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10"
				aria-hidden="true"
			>
				<ClipboardListOutline class="h-5 w-5 text-primary" />
			</div>
			<div class="min-w-0 flex-1">
				<h2
					class="line-clamp-2 text-lg font-semibold leading-snug transition-colors group-hover:text-primary"
				>
					{checklist.name}
				</h2>
				<p class="text-sm text-base-content/70">{$t('adventures.checklist')}</p>
			</div>

			<div class="-me-1 -mt-1 flex shrink-0 items-center">
				<button
					class="btn btn-ghost btn-square btn-sm"
					onclick={() => (isDetailsOpen = true)}
					aria-label={$t('adventures.view')}
					type="button"
				>
					<Launch class="h-5 w-5" />
				</button>
				{#if canEdit}
					<Menu label={$t('cards.item_actions')}>
						{#snippet children({ close })}
							<li>
								<button
									onclick={() => {
										close();
										editChecklist();
									}}
								>
									<FileDocumentEdit class="h-4 w-4" />
									{$t('lodging.edit')}
								</button>
							</li>
							{#if itineraryItem && itineraryItem.id}
								<div class="divider my-1"></div>
								{#if !itineraryItem.is_global}
									<li>
										<button
											onclick={() => {
												close();
												dispatch('moveToGlobal', { type: 'checklist', id: checklist.id });
											}}
										>
											<Globe class="h-4 w-4" />
											{$t('itinerary.move_to_trip_context')}
										</button>
									</li>
									<li>
										<button
											onclick={() => {
												close();
												changeDay();
											}}
										>
											<Calendar class="h-4 w-4" />
											{$t('itinerary.change_day')}
										</button>
									</li>
								{/if}
								<li>
									<button
										class="text-error"
										onclick={() => {
											close();
											removeFromItinerary();
										}}
									>
										<CalendarRemove class="h-4 w-4" />
										{itineraryItem.is_global
											? $t('itinerary.remove_from_trip_context')
											: $t('itinerary.remove_from_itinerary')}
									</button>
								</li>
							{/if}
							<div class="divider my-1"></div>
							<li>
								<button
									class="text-error"
									onclick={() => {
										close();
										isWarningModalOpen = true;
									}}
								>
									<TrashCan class="h-4 w-4" />
									{$t('adventures.delete')}
								</button>
							</li>
						{/snippet}
					</Menu>
				{/if}
			</div>
		</div>

		{#if checklist.items.length > 0}
			<div class="space-y-1.5">
				<div class="flex items-center gap-2">
					<progress
						class="progress progress-primary h-1.5 flex-1"
						value={doneCount}
						max={checklist.items.length}
						aria-label={$t('cards.items_done', {
							values: { done: doneCount, total: checklist.items.length }
						})}
					></progress>
					<span class="shrink-0 text-xs text-base-content/70">
						{$t('cards.items_done', {
							values: { done: doneCount, total: checklist.items.length }
						})}
					</span>
				</div>

				<div class="space-y-0.5">
					{#each checklist.items.slice(0, 3) as item}
						{#if canEdit}
							<button
								type="button"
								onclick={() => toggleItemStatus(item.id)}
								disabled={updatingItemId === item.id}
								class="flex w-full items-center gap-2 rounded-lg px-2 py-1 text-start text-sm text-base-content/70 transition-colors hover:bg-base-200 disabled:opacity-60"
							>
								{#if updatingItemId === item.id}
									<span class="loading loading-spinner loading-xs text-primary"></span>
								{:else if item.is_checked}
									<CheckCircle class="h-4 w-4 shrink-0 text-success" />
								{:else}
									<CheckboxBlankCircleOutline class="h-4 w-4 shrink-0" />
								{/if}
								<span
									class="truncate"
									class:line-through={item.is_checked}
									class:opacity-60={item.is_checked}
								>
									{item.name}
								</span>
							</button>
						{:else}
							<div class="flex items-center gap-2 px-2 py-1 text-sm text-base-content/70">
								{#if item.is_checked}
									<CheckCircle class="h-4 w-4 shrink-0 text-success" />
								{:else}
									<CheckboxBlankCircleOutline class="h-4 w-4 shrink-0" />
								{/if}
								<span
									class="truncate"
									class:line-through={item.is_checked}
									class:opacity-60={item.is_checked}
								>
									{item.name}
								</span>
							</div>
						{/if}
					{/each}
					{#if checklist.items.length > 3}
						<p class="ps-8 text-sm text-base-content/70">
							+{checklist.items.length - 3}
							{$t('checklist.more_items')}
						</p>
					{/if}
				</div>
			</div>
		{/if}

		{#if checklist.date && checklist.date !== ''}
			<div class="mt-auto flex items-center gap-1.5 pt-1 text-sm text-base-content/70">
				<Calendar class="h-4 w-4 text-primary" />
				{formatDisplayDate(checklist.date, dateFormat, { timeZone: 'UTC' })}
			</div>
		{/if}
	</div>
</div>

<style>
	.line-clamp-2 {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
</style>
