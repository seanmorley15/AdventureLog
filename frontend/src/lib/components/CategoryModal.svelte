<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import type { Category } from '#lib/types.js';
	import { createEventDispatcher, onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { createIconSuggester } from '#lib/utils/emojiSuggest.js';

	import TagIcon from '~icons/mdi/tag-multiple';
	import PlusIcon from '~icons/mdi/plus';
	import PencilIcon from '~icons/mdi/pencil';
	import DeleteIcon from '~icons/mdi/delete';
	import SaveIcon from '~icons/mdi/content-save';
	import SearchIcon from '~icons/mdi/magnify';
	import InfoIcon from '~icons/mdi/information';
	import EmojiIcon from '~icons/mdi/emoticon-happy-outline';

	const dispatch = createEventDispatcher();

	interface Props {
		categories?: Category[];
	}

	let { categories = $bindable([]) }: Props = $props();

	let categoryToEdit: Category | null = $state(null);
	let categoryToDelete: Category | null = $state(null);
	let newCategory = $state({ display_name: '', icon: '' });
	const suggestIcon = createIconSuggester(() => newCategory);
	let isChanged = $state(false);
	let hasLoaded = $state(false);
	let warningMessage: string | null = $state(null);
	let showEmojiPickerAdd = $state(false);
	let showEmojiPickerEdit = $state(false);
	let searchTerm = $state('');
	/** On phones the form opens from "New category", so the list comes first; wider screens show both. */
	let showAdd = $state(false);

	let filteredCategories = $derived(
		categories
			.filter((category) => {
				if (!searchTerm.trim()) return true;
				return category.display_name.toLowerCase().includes(searchTerm.toLowerCase());
			})
			.sort((a, b) => {
				const usageDiff = (b.num_locations || 0) - (a.num_locations || 0);
				if (usageDiff !== 0) return usageDiff;
				return a.display_name.localeCompare(b.display_name);
			})
	);

	onMount(async () => {
		void import('emoji-picker-element');
		await loadCategories();
	});

	async function loadCategories() {
		try {
			const res = await fetch('/api/categories');
			if (res.ok) {
				categories = await res.json();
			}
		} catch (err) {
			console.error('Failed to load categories:', err);
		} finally {
			hasLoaded = true;
		}
	}

	/** Escape in a row that is being edited or removed leaves only that row. */
	function rowEscape(event: KeyboardEvent) {
		if (event.key !== 'Escape' || !(categoryToEdit || categoryToDelete)) return;
		event.preventDefault();
		event.stopPropagation();
		cancelEdit();
		cancelDelete();
	}

	function isDirty(): boolean {
		const editing = categoryToEdit;
		const saved = categories.find((category) => category.id === editing?.id);
		return (
			newCategory.display_name.trim() !== '' ||
			(!!editing && (editing.display_name !== saved?.display_name || editing.icon !== saved?.icon))
		);
	}

	const focusHere = (node: HTMLElement) => node.focus();

	function handleEmojiSelectAdd(event: CustomEvent) {
		newCategory.icon = event.detail.unicode;
		showEmojiPickerAdd = false;
	}

	function handleEmojiSelectEdit(event: CustomEvent) {
		if (categoryToEdit) {
			categoryToEdit.icon = event.detail.unicode;
		}
		showEmojiPickerEdit = false;
	}

	async function createCategory(event: Event) {
		event.preventDefault();

		const nameTrimmed = newCategory.display_name.trim();
		if (!nameTrimmed) {
			warningMessage = $t('categories.name_required');
			return;
		}
		warningMessage = null;

		const payload = {
			display_name: nameTrimmed,
			name: nameTrimmed
				.toLowerCase()
				.replace(/\s+/g, '_')
				.replace(/[^a-z0-9_]/g, ''),
			icon: newCategory.icon.trim() || '🌍'
		};

		try {
			const res = await fetch('/api/categories', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload)
			});
			if (res.ok) {
				const created = await res.json();
				categories = [...categories, created];
				isChanged = true;
				newCategory = { display_name: '', icon: '' };
				showEmojiPickerAdd = false;
				showAdd = false;
			}
		} catch (err) {
			console.error('Failed to create category:', err);
		}
	}

	async function saveCategory(event: Event) {
		event.preventDefault();
		if (!categoryToEdit) return;

		const nameTrimmed = categoryToEdit.display_name.trim();
		if (!nameTrimmed) {
			warningMessage = $t('categories.name_required');
			return;
		}
		warningMessage = null;

		try {
			const res = await fetch(`/api/categories/${categoryToEdit.id}`, {
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ ...categoryToEdit, display_name: nameTrimmed })
			});
			if (res.ok) {
				const updated = await res.json();
				categories = categories.map((c) => (c.id === updated.id ? updated : c));
				categoryToEdit = null;
				isChanged = true;
				showEmojiPickerEdit = false;
			}
		} catch (err) {
			console.error('Failed to save category:', err);
		}
	}

	function startEdit(category: Category) {
		categoryToEdit = { ...category };
		categoryToDelete = null;
		showEmojiPickerAdd = false;
		showEmojiPickerEdit = false;
	}

	function cancelEdit() {
		categoryToEdit = null;
		showEmojiPickerEdit = false;
	}

	function requestDelete(category: Category) {
		if (category.name === 'general') return;
		categoryToDelete = category;
		categoryToEdit = null;
	}

	function cancelDelete() {
		categoryToDelete = null;
	}

	async function confirmDelete(category: Category) {
		if (category.name === 'general') return;

		try {
			const res = await fetch(`/api/categories/${category.id}`, {
				method: 'DELETE'
			});
			if (res.ok) {
				categories = categories.filter((c) => c.id !== category.id);
				isChanged = true;
				categoryToDelete = null;
			}
		} catch (err) {
			console.error('Failed to delete category:', err);
		}
	}
</script>

<AppDialog
	size="lg"
	icon={TagIcon}
	title={$t('categories.manage_categories')}
	{isDirty}
	onClose={() => dispatch('close')}
>
	{#if warningMessage}
		<div role="alert" class="alert alert-warning shadow-xs mb-4 shrink-0">
			<InfoIcon class="w-5 h-5 shrink-0" />
			<span class="text-sm md:text-base">{warningMessage}</span>
		</div>
	{/if}

	<div class="grid gap-6 md:grid-cols-[minmax(0,1fr)_20rem] md:gap-8">
		<section class="order-2 min-w-0 md:order-1" aria-labelledby="existing-categories-heading">
			<div class="mb-3 flex flex-col gap-3">
				<div class="flex min-h-8 items-center justify-between gap-2">
					<h3 id="existing-categories-heading" class="flex items-center gap-2 text-lg font-bold">
						{$t('adventures.categories')}
						{#if hasLoaded}<span class="badge badge-sm">{categories.length}</span>{/if}
					</h3>
					{#if !showAdd}
						<button
							type="button"
							class="btn btn-primary btn-sm md:hidden"
							onclick={() => (showAdd = true)}
						>
							<PlusIcon class="h-4 w-4" />
							{$t('categories.new_category')}
						</button>
					{/if}
				</div>
				{#if hasLoaded && categories.length > 0}
					<label class="input flex w-full items-center gap-2">
						<SearchIcon class="w-4 h-4 opacity-50 shrink-0" />
						<input
							type="search"
							class="grow min-w-0"
							placeholder={$t('navbar.search')}
							bind:value={searchTerm}
						/>
					</label>
				{/if}
			</div>
			{#if !hasLoaded}
				<div class="flex justify-center items-center py-16">
					<span class="loading loading-spinner loading-md text-primary"></span>
				</div>
			{:else if categories.length === 0}
				<div
					class="flex flex-col items-center justify-center py-16 text-base-content/70 px-4 text-center"
				>
					<TagIcon class="w-10 h-10 opacity-40 mb-3" />
					<p>{$t('categories.no_categories_found')}</p>
				</div>
			{:else if filteredCategories.length === 0}
				<div class="flex items-center justify-center py-12 text-base-content/70 px-4 text-center">
					<p>{$t('categories.no_categories_found')}</p>
				</div>
			{:else}
				<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
				<ul class="space-y-2 min-w-0" onkeydown={rowEscape}>
					{#each filteredCategories as category (category.id)}
						<li class="min-w-0">
							{#if categoryToEdit?.id === category.id}
								<div
									class="rounded-xl border-2 border-primary/30 bg-primary/5 p-4 space-y-3 min-w-0 overflow-hidden"
								>
									<p class="text-sm font-medium text-primary">
										{$t('categories.edit_category')}
									</p>
									<form onsubmit={saveCategory} class="space-y-3 min-w-0">
										<div class="space-y-3">
											<div class="flex flex-col min-w-0">
												<label class="field-label" for="edit-category-name"
													>{$t('categories.category_name')}</label
												>
												<input
													id="edit-category-name"
													{@attach focusHere}
													type="text"
													class="input w-full min-w-0 bg-base-100"
													bind:value={categoryToEdit.display_name}
													required
												/>
											</div>
											<div class="flex flex-col min-w-0">
												<label class="field-label" for="edit-category-icon"
													>{$t('categories.icon')}</label
												>
												<div class="join w-full min-w-0">
													<input
														id="edit-category-icon"
														type="text"
														class="input join-item flex-1 min-w-0 w-0 bg-base-100"
														bind:value={categoryToEdit.icon}
													/>
													<button
														type="button"
														onclick={() => {
															showEmojiPickerEdit = !showEmojiPickerEdit;
															showEmojiPickerAdd = false;
														}}
														class="icon-join-btn btn join-item btn-square shrink-0"
														aria-pressed={showEmojiPickerEdit}
														aria-label={$t('categories.icon')}
													>
														<EmojiIcon class="w-5 h-5" />
													</button>
												</div>
											</div>
										</div>

										{#if showEmojiPickerEdit}
											<div
												class="rounded-xl border border-base-300 bg-base-100 overflow-y-auto max-h-64 max-w-full"
											>
												<emoji-picker onemoji-click={handleEmojiSelectEdit}></emoji-picker>
											</div>
										{/if}

										<div class="flex flex-wrap justify-end gap-2">
											<button type="button" class="btn btn-outline btn-sm" onclick={cancelEdit}>
												{$t('adventures.cancel')}
											</button>
											<button type="submit" class="btn btn-primary btn-sm gap-2">
												<SaveIcon class="w-4 h-4" />
												{$t('notes.save')}
											</button>
										</div>
									</form>
								</div>
							{:else if categoryToDelete?.id === category.id}
								<div
									class="rounded-xl border border-error/30 bg-error/5 p-4 flex flex-col gap-3 min-w-0 overflow-hidden"
								>
									<p class="text-sm">
										{$t('adventures.remove')}
										<span class="font-semibold">{category.display_name}</span>?
									</p>
									<div class="flex flex-wrap gap-2 shrink-0 justify-end">
										<button
											type="button"
											class="btn btn-outline btn-sm"
											{@attach focusHere}
											onclick={cancelDelete}
										>
											{$t('adventures.cancel')}
										</button>
										<button
											type="button"
											class="btn btn-error btn-sm gap-2"
											onclick={() => confirmDelete(category)}
										>
											<DeleteIcon class="w-4 h-4" />
											{$t('adventures.remove')}
										</button>
									</div>
								</div>
							{:else}
								<div
									class="group flex items-center gap-3 p-3 rounded-xl border border-base-300 hover:border-primary/40 hover:bg-primary/5 transition-colors"
								>
									<span
										class="flex items-center justify-center w-11 h-11 rounded-xl bg-base-100 border border-base-300 text-xl shrink-0"
									>
										{category.icon || '🌍'}
									</span>
									<div class="flex-1 min-w-0">
										<div class="font-medium truncate">{category.display_name}</div>
										<div class="text-sm text-base-content/70">
											{category.num_locations || 0}
											{$t('locations.locations')}
										</div>
									</div>
									<!-- Someone else's category is never changed from here. -->
									<div class="flex gap-1 shrink-0" class:hidden={category.read_only}>
										<button
											type="button"
											onclick={() => startEdit(category)}
											class="btn btn-ghost btn-sm btn-square"
											aria-label={$t('lodging.edit')}
										>
											<PencilIcon class="w-4 h-4" />
										</button>
										{#if category.name !== 'general'}
											<button
												type="button"
												onclick={() => requestDelete(category)}
												class="btn btn-ghost btn-sm btn-square text-error hover:bg-error/10"
												aria-label={$t('adventures.remove')}
											>
												<DeleteIcon class="w-4 h-4" />
											</button>
										{/if}
									</div>
								</div>
							{/if}
						</li>
					{/each}
				</ul>
			{/if}
		</section>

		<section
			class="order-1 min-w-0 self-start md:sticky md:top-0 md:order-2 {showAdd
				? ''
				: 'max-md:hidden'}"
			aria-labelledby="add-category-heading"
		>
			<h3 id="add-category-heading" class="mb-3 text-lg font-bold">
				{$t('categories.new_category')}
			</h3>
			<form onsubmit={createCategory} class="space-y-4 w-full min-w-0 box-border">
				<div class="flex flex-col min-w-0 w-full">
					<label class="field-label" for="new-category-name">{$t('categories.category_name')}</label
					>
					<input
						id="new-category-name"
						type="text"
						class="input w-full min-w-0 bg-base-100"
						bind:value={newCategory.display_name}
						oninput={suggestIcon}
						placeholder={$t('categories.category_name')}
						required
					/>
				</div>

				<div class="flex flex-col min-w-0 w-full">
					<label class="field-label" for="new-category-icon">{$t('categories.icon')}</label>
					<div class="join w-full min-w-0">
						<input
							id="new-category-icon"
							type="text"
							class="input join-item flex-1 min-w-0 w-0 bg-base-100"
							bind:value={newCategory.icon}
							placeholder="🌍"
						/>
						<button
							type="button"
							onclick={() => {
								showEmojiPickerAdd = !showEmojiPickerAdd;
								showEmojiPickerEdit = false;
							}}
							class="icon-join-btn btn join-item btn-square shrink-0"
							aria-pressed={showEmojiPickerAdd}
							aria-label={$t('categories.icon')}
						>
							<EmojiIcon class="w-5 h-5" />
						</button>
					</div>
				</div>

				{#if showEmojiPickerAdd}
					<div
						class="emoji-picker-shell rounded-xl border border-base-300 bg-base-200/30 overflow-y-auto overflow-x-hidden w-full"
					>
						<emoji-picker onemoji-click={handleEmojiSelectAdd}></emoji-picker>
					</div>
				{/if}

				<div class="flex gap-2">
					<button
						type="button"
						class="btn btn-outline flex-1 md:hidden"
						onclick={() => {
							showAdd = false;
							showEmojiPickerAdd = false;
							newCategory = { display_name: '', icon: '' };
						}}
					>
						{$t('adventures.cancel')}
					</button>
					<button
						type="submit"
						class="btn btn-primary flex-1 gap-2"
						disabled={!newCategory.display_name.trim()}
					>
						<PlusIcon class="w-4 h-4" />
						{$t('collection.create')}
					</button>
				</div>
			</form>
		</section>
	</div>
	{#snippet footer({ close })}
		{#if isChanged}
			<p class="mr-auto flex items-center gap-2 text-sm text-base-content/70">
				<InfoIcon class="h-4 w-4 shrink-0 text-info" />
				{$t('categories.location_update_after_refresh')}
			</p>
		{/if}
		<button type="button" class="btn btn-primary" onclick={close}>{$t('adventures.done')}</button>
	{/snippet}
</AppDialog>

<style>
	/* DaisyUI .btn fill uses --btn-bg (base-200). bg-base-100 only wins on hover. */
	.icon-join-btn,
	.icon-join-btn:hover,
	.icon-join-btn:active,
	.icon-join-btn:focus-visible {
		--btn-bg: var(--color-base-100);
		--btn-border: color-mix(in oklab, var(--color-base-content) 20%, #0000);
		--btn-fg: var(--color-base-content);
	}

	.emoji-picker-shell {
		max-height: 14rem;
	}

	@media (min-width: 768px) {
		.emoji-picker-shell {
			max-height: 16rem;
		}
	}

	emoji-picker {
		width: 100%;
		max-width: 100%;
		box-sizing: border-box;
		--num-columns: 7;
	}

	@media (min-width: 768px) {
		emoji-picker {
			--num-columns: 8;
		}
	}
</style>
