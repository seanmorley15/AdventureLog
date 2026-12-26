<script lang="ts">
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import type { Collection, Checklist, User, ChecklistItem } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	const dispatch = createEventDispatcher();
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';

	import CheckboxIcon from '~icons/mdi/checkbox-multiple-marked-outline';
	import DayField from './shared/DayField.svelte';
	import EditorActions from './shared/EditorActions.svelte';
	import EditorSection from './shared/EditorSection.svelte';
	import NameField from './shared/NameField.svelte';
	import { formSnapshot } from '#lib/form-draft.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { addToast } from '#lib/toasts.js';
	import CalendarIcon from '~icons/mdi/calendar';
	import PlusIcon from '~icons/mdi/plus';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import EyeIcon from '~icons/mdi/eye-outline';
	import EyeOffIcon from '~icons/mdi/eye-off-outline';

	interface Props {
		checklist?: Checklist | null;
		collection: Collection;
		user?: User | null;
		initialVisitDate?: string | null;
	}

	let { checklist = null, collection, user = null, initialVisitDate = null }: Props = $props();

	// The name is marked once saving without it was tried.
	let showMissing = $state(false);
	let nameField: NameField | null = $state(null);
	// What the form held on opening.
	let untouched = '';

	let warning: string | null = $state('');

	let isReadOnly = $derived(
		!(checklist && user?.uuid == checklist?.user) &&
			!(
				user &&
				collection &&
				collection.shared_with &&
				collection.shared_with.includes(user.uuid)
			) &&
			!!checklist
	);
	let newItem: string = $state('');

	let initialName = $derived(checklist?.name || '');

	/** Moves the typed item into the list; false when it is empty or already there. */
	function addItem(): boolean {
		const name = newItem.trim();
		if (!name) {
			warning = $t('checklist.item_cannot_be_empty');
			return false;
		}
		if (newChecklist.items.some((item) => item.name.trim() === name)) {
			warning = $t('checklist.item_already_exists');
			return false;
		}
		newChecklist.items.push({
			name,
			is_checked: false,
			id: '',
			user: '',
			checklist: 0,
			created_at: '',
			updated_at: ''
		});
		newItem = '';
		warning = '';
		return true;
	}

	const getSeedDate = (): string | null => {
		if (checklist?.date) return checklist.date;
		if (initialVisitDate) return initialVisitDate;
		return null;
	};

	let newChecklist = $state({
		name: '',
		date: null as string | null,
		items: [] as ChecklistItem[],
		collection: '',
		is_public: false
	});
	let previousChecklistId: string | null | undefined = undefined;

	$effect.pre(() => {
		const sourceId = checklist?.id ?? null;
		if (sourceId === previousChecklistId) return;

		previousChecklistId = sourceId;
		newChecklist = {
			name: checklist?.name || '',
			date: getSeedDate() || null,
			// A copy: ticking something and then discarding leaves the list as it was.
			items: untrack(() => $state.snapshot(checklist?.items ?? [])) as ChecklistItem[],
			collection: collection.id,
			// A collection's visibility no longer sets its checklists' own flag.
			is_public: checklist?.is_public ?? false
		};
		untouched = untrack(() => formSnapshot(draftFields()));
	});

	function draftFields() {
		return { name: newChecklist.name, date: newChecklist.date, items: newChecklist.items, newItem };
	}

	function isDirty(): boolean {
		return !isReadOnly && formSnapshot(draftFields()) !== untouched;
	}

	const uid = $props.id();
	let isSaving = $state(false);

	function close() {
		dispatch('close');
	}

	const done = $derived(newChecklist.items.filter((item) => item.is_checked).length);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (isSaving || isReadOnly) return;
		if (!newChecklist.name.trim()) {
			showMissing = true;
			nameField?.focus();
			return;
		}
		// An item typed but not added yet belongs to the list too.
		if (newItem.trim() && !addItem()) return;
		// handles empty date
		if (newChecklist.date == '') {
			newChecklist.date = null;
		}
		// Items added in this dialog have no id yet; the server gives them one.
		const body = JSON.stringify({
			...newChecklist,
			items: newChecklist.items.map(({ id, ...item }) => (id ? { id, ...item } : item))
		});

		isSaving = true;
		try {
			const res = await fetch(
				checklist?.id ? `/api/checklists/${checklist.id}` : `/api/checklists/`,
				{
					method: checklist?.id ? 'PATCH' : 'POST',
					headers: {
						'Content-Type': 'application/json'
					},
					body
				}
			);
			const data = await res.json().catch(() => null);
			if (res.ok && data) {
				dispatch(checklist?.id ? 'save' : 'create', data);
			} else {
				addToast('error', apiErrorMessage(data, $t('checklist.failed_to_save')));
			}
		} catch {
			addToast('error', $t('adventures.save_offline'));
		} finally {
			isSaving = false;
		}
	}
</script>

<AppDialog
	size="lg"
	icon={CheckboxIcon}
	title={$t(
		!checklist?.id
			? 'checklist.new_checklist'
			: isReadOnly
				? 'checklist.checklist_viewer'
				: 'checklist.editing_checklist'
	)}
	subtitle={initialName}
	busy={isSaving}
	{isDirty}
	onClose={close}
>
	<form
		id="{uid}-form"
		class="grid items-start gap-4 lg:grid-cols-[1fr_20rem]"
		method="post"
		novalidate
		onsubmit={save}
	>
		<EditorSection title={$t('adventures.checklist')} icon={CheckboxIcon}>
			<NameField
				bind:this={nameField}
				bind:value={newChecklist.name}
				placeholder={$t('checklist.enter_checklist_title')}
				{showMissing}
				readonly={isReadOnly}
			/>

			{#if !isReadOnly}
				<div>
					<label class="field-label" for="new-item">{$t('checklist.add_new_item')}</label>
					<div class="join w-full">
						<input
							type="text"
							id="new-item"
							placeholder={$t('checklist.new_item')}
							bind:value={newItem}
							oninput={() => (warning = '')}
							aria-invalid={warning ? 'true' : undefined}
							aria-describedby={warning ? `${uid}-item-error` : undefined}
							class={['input join-item min-w-0 flex-1', warning && 'input-error']}
							onkeydown={(e) => {
								if (e.key === 'Enter') {
									e.preventDefault();
									addItem();
								}
							}}
						/>
						<button type="button" class="btn btn-outline join-item" onclick={addItem}>
							<PlusIcon class="h-4 w-4" />
							{$t('adventures.add')}
						</button>
					</div>
					{#if warning}
						<p id="{uid}-item-error" class="mt-1 text-sm text-error" role="alert">{warning}</p>
					{/if}
				</div>
			{/if}

			{#if newChecklist.items.length > 0}
				<div>
					<p class="mb-1 text-sm text-base-content/70">
						{done} / {newChecklist.items.length}
						{$t('checklist.completed')}
					</p>
					<ul class="divide-y divide-base-300 border-y border-base-300">
						{#each newChecklist.items as item, i (item)}
							<li class="flex items-center gap-2 py-1">
								<input
									type="checkbox"
									bind:checked={item.is_checked}
									class="checkbox checkbox-primary checkbox-sm"
									aria-label={item.name}
									disabled={isReadOnly}
								/>
								<input
									type="text"
									bind:value={item.name}
									aria-label={$t('checklist.item')}
									class={[
										'input input-ghost min-w-0 flex-1',
										item.is_checked && 'text-base-content/70 line-through'
									]}
									readonly={isReadOnly}
								/>
								{#if !isReadOnly}
									<button
										type="button"
										class={['btn btn-square btn-ghost btn-sm', item.is_private && 'text-primary']}
										aria-pressed={!!item.is_private}
										aria-label={$t('share.private_from_story')}
										title={$t('share.private_from_story')}
										onclick={() => (item.is_private = !item.is_private)}
									>
										{#if item.is_private}
											<EyeOffIcon class="h-4 w-4" />
										{:else}
											<EyeIcon class="h-4 w-4" />
										{/if}
									</button>
									<button
										type="button"
										class="btn btn-square btn-ghost btn-sm text-error"
										aria-label={$t('adventures.remove')}
										title={$t('adventures.remove')}
										onclick={() => newChecklist.items.splice(i, 1)}
									>
										<DeleteIcon class="h-4 w-4" />
									</button>
								{/if}
							</li>
						{/each}
					</ul>
				</div>
			{:else}
				<EmptyState compact icon={CheckboxIcon} title={$t('checklist.no_items_yet')} />
			{/if}
		</EditorSection>

		<EditorSection title={$t('adventures.details')} icon={CalendarIcon}>
			<DayField bind:value={newChecklist.date} {collection} readonly={isReadOnly} />
		</EditorSection>
	</form>
	{#snippet footer({ close })}
		{#if isReadOnly}
			<button type="button" class="btn btn-outline" onclick={close}>{$t('about.close')}</button>
		{:else}
			<EditorActions
				isNew={false}
				canGoBack={false}
				saving={isSaving}
				onBack={close}
				form="{uid}-form"
			/>
		{/if}
	{/snippet}
</AppDialog>
