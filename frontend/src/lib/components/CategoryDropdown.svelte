<script lang="ts">
	import { apiErrorMessage } from '#lib/api/index.js';
	import { onMount, tick } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { Category } from '#lib/types.js';
	import { createIconSuggester } from '#lib/utils/emojiSuggest.js';
	import { shouldFlipDropdownUp } from '#lib/utils/flipDropdown.js';
	import ChevronDown from '~icons/mdi/chevron-down';
	import CheckIcon from '~icons/mdi/check';
	import CloseIcon from '~icons/mdi/close';
	import EmojiIcon from '~icons/mdi/emoticon-happy-outline';
	import PlusIcon from '~icons/mdi/plus';
	import SearchIcon from '~icons/mdi/magnify';

	interface Props {
		selected_category?: Category | null;
		searchTerm?: string;
		id?: string;
	}

	let {
		selected_category = $bindable(null),
		searchTerm = $bindable(''),
		id = undefined
	}: Props = $props();

	const emptyCategory: Category = {
		name: '',
		display_name: '',
		icon: '',
		id: '',
		user: '',
		num_locations: 0
	};

	let newCategory: Category = $state({ ...emptyCategory });
	let categories: Category[] = $state([]);
	let isOpen = $state(false);
	let openUpward = $state(false);
	let isEmojiPickerVisible = $state(false);
	let isCreatingCategory = $state(false);
	let createError: string | null = $state(null);
	let dropdownRef: HTMLDivElement | undefined = $state();
	let triggerRef: HTMLButtonElement | undefined = $state();
	let searchInputRef: HTMLInputElement | undefined = $state();
	/** The "New category" form is open, in place of its row under the list. */
	let isAdding = $state(false);

	let sortedCategories = $derived(
		[...categories].sort((a, b) => {
			const usageDiff = (b.num_locations || 0) - (a.num_locations || 0);
			if (usageDiff !== 0) return usageDiff;
			return a.display_name.localeCompare(b.display_name);
		})
	);

	let filteredCategories = $derived(
		sortedCategories.filter((category) => {
			if (!searchTerm) return true;
			return category.display_name.toLowerCase().includes(searchTerm.toLowerCase());
		})
	);

	function closeDropdown() {
		isOpen = false;
		isAdding = false;
		isEmojiPickerVisible = false;
		createError = null;
		searchTerm = '';
	}

	const focusHere = (node: HTMLElement) => node.focus();

	/** Starts with what was searched for: it is what was missing from the list. */
	function openAdd() {
		const typed = searchTerm.trim();
		if (typed && filteredCategories.length === 0) {
			newCategory.display_name = typed;
			suggestIcon();
		}
		isAdding = true;
	}

	/** Escape closes the list, or first the form in it, and not the dialog around them. */
	function panelEscape(event: KeyboardEvent) {
		if (event.key !== 'Escape') return;
		event.preventDefault();
		event.stopPropagation();
		if (isAdding) {
			isAdding = false;
			isEmojiPickerVisible = false;
			searchInputRef?.focus();
		} else {
			closeDropdown();
			triggerRef?.focus();
		}
	}

	async function openDropdown() {
		openUpward = shouldFlipDropdownUp(dropdownRef);
		isOpen = true;
		await tick();
		// Not on touch screens, where the keyboard would cover the list.
		if (window.matchMedia('(pointer: fine)').matches) searchInputRef?.focus();
	}

	function toggleDropdown() {
		isOpen ? closeDropdown() : openDropdown();
	}

	function toggleEmojiPicker() {
		isEmojiPickerVisible = !isEmojiPickerVisible;
	}

	function selectCategory(category: Category) {
		selected_category = category;
		closeDropdown();
	}

	function categorySlug(displayName: string) {
		return displayName
			.toLowerCase()
			.replace(/\s+/g, '_')
			.replace(/[^a-z0-9_]/g, '');
	}

	function findExistingCategory(name: string, displayName: string) {
		return categories.find(
			(category) =>
				category.name === name || category.display_name.toLowerCase() === displayName.toLowerCase()
		);
	}

	async function createCustomCategory() {
		const displayName = newCategory.display_name.trim();
		if (!displayName || isCreatingCategory) return;

		const name = categorySlug(displayName) || displayName.toLowerCase();
		const icon = newCategory.icon.trim() || '🌍';
		createError = null;

		const existing = findExistingCategory(name, displayName);
		if (existing) {
			selectCategory(existing);
			newCategory = { ...emptyCategory };
			return;
		}

		isCreatingCategory = true;
		try {
			const res = await fetch('/api/categories', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					display_name: displayName,
					name,
					icon
				})
			});

			if (res.ok) {
				const created: Category = await res.json();
				categories = [created, ...categories];
				selectCategory(created);
				newCategory = { ...emptyCategory };
				return;
			}

			try {
				const listRes = await fetch('/api/categories');
				if (listRes.ok) {
					const data = await listRes.json();
					if (Array.isArray(data)) {
						categories = data;
						const match = findExistingCategory(name, displayName);
						if (match) {
							selectCategory(match);
							newCategory = { ...emptyCategory };
							return;
						}
					}
				}
			} catch {
				// Fall through to the create error below.
			}

			const errorData = await res.json().catch(() => ({}));
			createError = apiErrorMessage(errorData, $t('adventures.error_occurred'));
		} catch (error) {
			console.error('Unable to create category', error);
			createError = $t('adventures.error_occurred');
		} finally {
			isCreatingCategory = false;
		}
	}

	function handleCategoryNameKeydown(event: KeyboardEvent) {
		if (event.key === 'Enter') {
			event.preventDefault();
			createCustomCategory();
		}
	}

	const suggestIcon = createIconSuggester(() => newCategory);

	function handleEmojiSelect(event: CustomEvent) {
		newCategory.icon = event.detail.unicode;
		isEmojiPickerVisible = false;
	}

	onMount(() => {
		const loadData = async () => {
			try {
				await import('emoji-picker-element');
			} catch (error) {
				console.error('Emoji picker failed to load', error);
			}

			try {
				const res = await fetch('/api/categories');
				const data = await res.json();
				categories = Array.isArray(data) ? data : [];
			} catch (error) {
				console.error('Unable to load categories', error);
			}
		};

		loadData();

		const handleOutside = (event: Event) => {
			if (!dropdownRef) return;
			const target = event.target as Node | null;
			if (target && !dropdownRef.contains(target)) {
				closeDropdown();
			}
		};

		const handleKeyDown = (event: KeyboardEvent) => {
			if (event.key === 'Escape') {
				closeDropdown();
			}
		};

		const outsideEvents: Array<keyof DocumentEventMap> = ['pointerdown', 'mousedown', 'touchstart'];
		outsideEvents.forEach((eventName) => document.addEventListener(eventName, handleOutside));
		document.addEventListener('keydown', handleKeyDown);

		return () => {
			outsideEvents.forEach((eventName) => document.removeEventListener(eventName, handleOutside));
			document.removeEventListener('keydown', handleKeyDown);
		};
	});
</script>

<div class="relative w-full" bind:this={dropdownRef}>
	<button
		type="button"
		{id}
		bind:this={triggerRef}
		class="input w-full h-12 min-h-12 flex justify-between items-center gap-2 cursor-pointer font-normal text-start"
		aria-haspopup="listbox"
		aria-expanded={isOpen}
		onclick={toggleDropdown}
	>
		<span class="flex min-w-0 items-center gap-2">
			{#if selected_category && selected_category.name}
				<span class="text-lg">{selected_category.icon}</span>
				<span class="truncate">{selected_category.display_name}</span>
			{:else}
				<span class="text-base-content/70">{$t('categories.select_category')}</span>
			{/if}
		</span>
		<ChevronDown
			class="h-5 w-5 shrink-0 text-base-content/60 transition-transform duration-200 {isOpen
				? 'rotate-180'
				: ''}"
		/>
	</button>

	{#if isOpen}
		<button
			type="button"
			class="fixed inset-0 z-40 bg-black/50 sm:hidden"
			tabindex="-1"
			aria-label={$t('about.close')}
			onclick={closeDropdown}
		></button>

		<!-- A sheet from the bottom on phones, a menu under the field on wider screens. -->
		<!-- svelte-ignore a11y_no_static_element_interactions -->
		<div
			class="z-50 flex flex-col overflow-hidden border border-base-300 bg-base-100 max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:max-h-[85dvh] max-sm:rounded-t-3xl max-sm:shadow-2xl sm:absolute sm:inset-x-0 sm:max-h-96 sm:rounded-box sm:shadow-xl {openUpward
				? 'sm:bottom-full sm:mb-1'
				: 'sm:top-full sm:mt-1'}"
			onkeydown={panelEscape}
		>
			<div class="flex items-center justify-between px-4 pt-4 sm:hidden">
				<h2 class="text-lg font-semibold">{$t('categories.select_category')}</h2>
				<button
					type="button"
					class="btn btn-ghost btn-sm btn-circle"
					aria-label={$t('about.close')}
					title={$t('about.close')}
					onclick={closeDropdown}
				>
					<CloseIcon class="h-5 w-5" />
				</button>
			</div>

			{#if categories.length > 0}
				<div class="shrink-0 border-b border-base-300 p-3 max-sm:px-4">
					<label class="input w-full">
						<SearchIcon class="h-4 w-4 opacity-60" />
						<input
							type="search"
							placeholder={$t('navbar.search')}
							aria-label={$t('navbar.search')}
							bind:value={searchTerm}
							bind:this={searchInputRef}
						/>
					</label>
				</div>
			{/if}

			<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain p-2">
				{#if filteredCategories.length > 0}
					<div
						class="grid grid-cols-1 gap-1 sm:grid-cols-2"
						role="listbox"
						aria-label={$t('categories.select_category')}
					>
						{#each filteredCategories as category (category.id)}
							{@const chosen = selected_category?.id === category.id}
							<button
								type="button"
								role="option"
								aria-selected={chosen}
								class="flex min-w-0 items-center gap-3 rounded-lg px-3 py-2 text-start transition-colors {chosen
									? 'bg-primary/10'
									: 'hover:bg-base-200'}"
								onclick={() => selectCategory(category)}
							>
								<span class="shrink-0 text-xl">{category.icon}</span>
								<span class="min-w-0 flex-1">
									<span class="block truncate text-sm font-medium">{category.display_name}</span>
									<span class="block text-xs text-base-content/70">
										{$t('locations.count', { values: { count: category.num_locations ?? 0 } })}
									</span>
								</span>
								{#if chosen}<CheckIcon class="h-5 w-5 shrink-0 text-primary" />{/if}
							</button>
						{/each}
					</div>
				{:else}
					<p class="py-8 text-center text-sm text-base-content/70">
						{categories.length > 0
							? $t('categories.no_categories_found')
							: $t('categories.no_categories_yet')}
					</p>
				{/if}
			</div>

			<div
				class="shrink-0 border-t border-base-300 p-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]"
			>
				{#if !isAdding}
					<button
						type="button"
						class="btn btn-ghost w-full justify-start gap-3 px-3 text-primary"
						onclick={openAdd}
					>
						<PlusIcon class="h-5 w-5" />
						{$t('categories.new_category')}
					</button>
				{:else}
					<div class="space-y-2 p-1">
						<div class="flex flex-wrap items-center gap-2">
							<input
								type="text"
								placeholder={$t('categories.category_name')}
								aria-label={$t('categories.category_name')}
								class="input min-w-40 flex-1"
								bind:value={newCategory.display_name}
								oninput={suggestIcon}
								onkeydown={handleCategoryNameKeydown}
								{@attach focusHere}
							/>
							<div class="join w-32 shrink-0">
								<input
									type="text"
									placeholder={$t('categories.icon')}
									aria-label={$t('categories.icon')}
									class="input join-item min-w-0 flex-1"
									bind:value={newCategory.icon}
								/>
								<button
									type="button"
									class="btn btn-square join-item h-auto self-stretch"
									class:btn-active={isEmojiPickerVisible}
									aria-pressed={isEmojiPickerVisible}
									aria-label={$t('categories.icon')}
									onclick={toggleEmojiPicker}
								>
									<EmojiIcon class="h-5 w-5" />
								</button>
							</div>
							<button
								type="button"
								class="btn btn-primary shrink-0 max-sm:flex-1"
								onclick={createCustomCategory}
								disabled={!newCategory.display_name.trim() || isCreatingCategory}
							>
								{#if isCreatingCategory}
									<span class="loading loading-spinner loading-xs"></span>
								{/if}
								{$t('adventures.add')}
							</button>
						</div>
						{#if createError}<p class="text-sm text-error">{createError}</p>{/if}
						{#if isEmojiPickerVisible}
							<div class="max-h-56 overflow-y-auto rounded-lg border border-base-300">
								<emoji-picker
									class="block w-full"
									style="width: 100%;"
									onemoji-click={handleEmojiSelect}
								></emoji-picker>
							</div>
						{/if}
					</div>
				{/if}
			</div>
		</div>
	{/if}
</div>
