<script lang="ts">
	import { createEventDispatcher, onDestroy, onMount, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import CategoryDropdown from '../CategoryDropdown.svelte';
	import LocationSearchMap from '../shared/LocationSearchMap.svelte';
	import MoneyInput from '../shared/MoneyInput.svelte';
	import StarInput from '../shared/StarInput.svelte';
	import MarkdownEditor from '../MarkdownEditor.svelte';
	import TagComplete from '../TagComplete.svelte';
	import { DEFAULT_CURRENCY, toMoneyValue } from '#lib/money.js';
	import { normalizeBasemapType } from '#lib';
	import { InvalidLinkError, saveLocation } from '#lib/location-save.js';
	import { LocationDuplicateChecker } from '#lib/location-duplicate-checker.svelte.js';
	import DuplicateLocationPrompt from './DuplicateLocationPrompt.svelte';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { linkLocationToCollection } from '#lib/collection-membership.js';
	import type {
		Category,
		Collection,
		DuplicateLocationMatch,
		Location,
		MoneyValue,
		User
	} from '#lib/types.js';
	import MapIcon from '~icons/mdi/map';
	import InfoIcon from '~icons/mdi/information';
	import CategoryIcon from '~icons/mdi/tag';
	import ArrowLeftIcon from '~icons/mdi/arrow-left';
	import SaveIcon from '~icons/mdi/content-save';
	import ClearIcon from '~icons/mdi/close-circle';

	const dispatch = createEventDispatcher();

	let isReverseGeocoding = $state(false);
	let defaultCurrency = $state(DEFAULT_CURRENCY);
	let moneyValue: MoneyValue = $state({ amount: null, currency: DEFAULT_CURRENCY });

	let location: {
		name: string;
		category: Category | null;
		rating: number;
		price: number | null;
		price_currency: string | null;
		is_public: boolean;
		link: string;
		description: string;
		latitude: number | null;
		longitude: number | null;
		location: string;
		tags: string[];
		collections?: string[];
	} = $state({
		name: '',
		category: null,
		rating: NaN,
		price: null,
		price_currency: DEFAULT_CURRENCY,
		is_public: false,
		link: '',
		description: '',
		latitude: null,
		longitude: null,
		location: '',
		tags: [],
		collections: []
	});

	let ownerUser: User | null = $state(null);
	let isSaving = $state(false);
	let isInitializing = $state(true);
	let linkError = $state('');
	let linkInput: HTMLInputElement | undefined = $state();
	const duplicates = new LocationDuplicateChecker();

	function toFiniteNumber(value: unknown): number | null {
		if (value === null || value === undefined) {
			return null;
		}
		const parsed = Number(value);
		return Number.isFinite(parsed) ? parsed : null;
	}

	interface Props {
		initialLocation?: any;
		currentUser?: any;
		editingLocation?: any;
		collection?: Collection | null;
		/** "Open existing" on the duplicate prompt (the modal closes first). */
		onOpenExisting?: (match: DuplicateLocationMatch) => void;
	}

	let {
		initialLocation = null,
		currentUser = null,
		editingLocation = $bindable(null),
		collection = null,
		onOpenExisting
	}: Props = $props();

	// A new location made outside any trip can be dropped into one of your collections as it is saved.
	const offerCollection = $derived(!collection && !editingLocation?.id);
	let ownCollections = $state<{ id: string; name: string }[]>([]);
	let pickedCollectionId = $state('');

	onMount(() => {
		if (!untrack(() => offerCollection)) return;
		void fetch('/api/collections/')
			.then((res) => (res.ok ? res.json() : null))
			.then((page) => {
				const rows = Array.isArray(page) ? page : (page?.results ?? []);
				ownCollections = rows.map((c: { id: string; name: string }) => ({
					id: c.id,
					name: c.name
				}));
			})
			.catch(() => {
				// The picker is optional: without the list it simply stays hidden.
			});
	});

	async function linkPickedCollection(locationId: string) {
		const collectionId = pickedCollectionId;
		pickedCollectionId = '';
		const change = await linkLocationToCollection(locationId, collectionId);
		if (change.ok) {
			addToast('success', $t('adventures.collection_link_location_success'));
		} else {
			addToast(
				'error',
				apiErrorMessage(change.error, $t('adventures.collection_link_location_error'))
			);
		}
	}

	// Sync props to local state without triggering reactive loops
	let user = $derived(currentUser);
	let locationToEdit = $derived(editingLocation);

	// Once a visit is rated, the location shows their average: its own rating is kept but not set here.
	const ratingFromVisits = $derived(
		editingLocation?.rating_summary?.count ? editingLocation.rating_summary : null
	);

	$effect(() => {
		defaultCurrency = (user && user.default_currency) || DEFAULT_CURRENCY;
	});

	// Derive moneyValue instead of using an effect to prevent loops
	$effect(() => {
		moneyValue =
			location.price === null
				? { amount: null, currency: location.price_currency || defaultCurrency }
				: toMoneyValue(location.price, location.price_currency, defaultCurrency);
	});

	// Use $effect.pre to ensure this runs before other effects
	$effect.pre(() => {
		if (location.price !== null && !location.price_currency) {
			location.price_currency = defaultCurrency;
		}
	});

	// Use $derived for initialSelection to prevent reactive loops
	let initialSelection: {
		name: string;
		lat: number;
		lng: number;
		location: string;
		category?: any;
	} | null = $derived.by(() => {
		const lat = toFiniteNumber(initialLocation?.latitude);
		const lng = toFiniteNumber(initialLocation?.longitude);
		return initialLocation && lat !== null && lng !== null
			? {
					name: initialLocation.name || '',
					lat,
					lng,
					location: initialLocation.location || ''
				}
			: null;
	});

	function handleLocationUpdate(
		event: CustomEvent<{ name?: string; lat: number; lng: number; location: string }>
	) {
		const { name, lat, lng, location: displayName } = event.detail;
		if (name) location.name = name;
		location.latitude = lat;
		location.longitude = lng;
		location.location = displayName;
	}

	// What the fields held when the form opened (or last saved). The modal asks before closing
	// over anything that differs.
	type FormFields = ReturnType<typeof formFields>;
	let savedFields: FormFields | null = null;

	function formFields() {
		return {
			name: location.name,
			category: location.category?.id || location.category?.name || '',
			rating: Number.isNaN(location.rating) ? null : location.rating,
			price: location.price,
			price_currency: location.price === null ? null : location.price_currency,
			is_public: location.is_public,
			link: location.link,
			description: location.description,
			latitude: location.latitude,
			longitude: location.longitude,
			location: location.location,
			tags: location.tags
		};
	}

	export function isDirty(): boolean {
		return savedFields !== null && JSON.stringify(formFields()) !== JSON.stringify(savedFields);
	}

	// The map fills in the display name for a clicked point by itself: that is not an edit.
	function handleMapInitialized() {
		if (!savedFields) return;
		savedFields = {
			...savedFields,
			latitude: location.latitude,
			longitude: location.longitude,
			location: location.location
		};
	}

	function handleLocationClear() {
		location.latitude = null;
		location.longitude = null;
		location.location = '';
	}

	$effect(() => {
		// Skip during initial setup to prevent loops
		if (isInitializing) return;

		if (locationToEdit?.id) {
			duplicates.reset();
			return;
		}

		duplicates.schedule({
			name: location.name,
			latitude: location.latitude,
			longitude: location.longitude,
			location: location.location
		});
	});

	onDestroy(() => duplicates.destroy());

	async function handleSave() {
		if (!location.name) {
			addToast('warning', $t('locations.name_required'));
			return;
		}

		linkError = '';
		isSaving = true;
		const creating = offerCollection;
		let savedId = '';
		try {
			const savedLocation = await saveLocation({
				location,
				locationToEdit,
				collectionId: collection?.id || null,
				defaultCurrency
			});
			savedId = savedLocation.id;
			location = {
				...location,
				...savedLocation,
				rating:
					typeof savedLocation.rating === 'number' && !Number.isNaN(savedLocation.rating)
						? savedLocation.rating
						: location.rating,
				link: savedLocation.link || location.link || '',
				description: savedLocation.description || location.description || '',
				location: savedLocation.location || location.location || '',
				tags: savedLocation.tags || location.tags || [],
				collections: savedLocation.collections || location.collections || []
			};
		} catch (error) {
			if (error instanceof InvalidLinkError) {
				linkError = $t('adventures.invalid_link');
				linkInput?.focus();
				return;
			}
			addToast('error', error instanceof Error ? error.message : $t('locations.save_failed'));
			return;
		} finally {
			isSaving = false;
		}

		if (creating && pickedCollectionId && savedId) await linkPickedCollection(savedId);

		savedFields = formFields();
		dispatch('save', {
			...location
		});
	}

	function handleBack() {
		dispatch('back');
	}

	onMount(() => {
		// Consolidate all initialization logic in one place
		// Use a flag to prevent effect triggers during initialization
		if (initialLocation && typeof initialLocation === 'object') {
			const lat = toFiniteNumber(initialLocation?.latitude);
			const lng = toFiniteNumber(initialLocation?.longitude);

			// Set coordinates if valid
			if (lat !== null && lng !== null) {
				location.latitude = lat;
				location.longitude = lng;
			}

			// Set basic fields
			if (!location.name) location.name = initialLocation.name || '';
			if (!location.link) location.link = initialLocation.link || '';
			if (!location.description) location.description = initialLocation.description || '';
			if (Number.isNaN(location.rating)) location.rating = initialLocation.rating || NaN;

			// Set price if not already set
			if (location.price === null || location.price === undefined) {
				const money = toMoneyValue(
					initialLocation.price,
					initialLocation.price_currency,
					defaultCurrency
				);
				location.price = money.amount;
				location.price_currency = money.currency;
			}

			if (location.is_public === false) location.is_public = initialLocation.is_public || false;

			// Set category
			if (!location.category || !location.category.id) {
				if (initialLocation.category && initialLocation.category.id) {
					location.category = initialLocation.category;
				}
			}

			// Set tags
			if (initialLocation.tags && Array.isArray(initialLocation.tags)) {
				location.tags = initialLocation.tags;
			}

			// Set collections
			if (initialLocation.collections && Array.isArray(initialLocation.collections)) {
				location.collections = initialLocation.collections.map((c: any) =>
					typeof c === 'string' ? c : c.id
				);
			} else if (
				locationToEdit &&
				locationToEdit.collections &&
				Array.isArray(locationToEdit.collections)
			) {
				location.collections = locationToEdit.collections.map((c: any) =>
					typeof c === 'string' ? c : c.id
				);
			}

			// Set location display name
			if (initialLocation.location) {
				location.location = initialLocation.location;
			}

			// Set owner user
			if (initialLocation.user) {
				ownerUser = initialLocation.user;
			}
		}

		// Mark initialization complete after a small delay to let effects settle
		setTimeout(() => {
			isInitializing = false;
			savedFields = formFields();
		}, 0);
	});
</script>

<div class="h-full min-h-0 flex flex-col">
	<div class="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 py-4 md:py-5 space-y-6">
		<!-- Basic Information Section -->
		<div class="card bg-base-100 border border-base-300">
			<div class="card-body p-6">
				<div class="flex items-center gap-3 mb-6">
					<div class="p-2 bg-primary/10 rounded-lg">
						<InfoIcon class="w-5 h-5 text-primary" />
					</div>
					<h2 class="text-xl font-bold text-base-content">{$t('adventures.basic_information')}</h2>
				</div>

				<div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
					<!-- Left Column -->
					<div class="space-y-4">
						<!-- Name Field -->
						<div class="flex flex-col">
							<label class="field-label" for="name">
								{$t('adventures.name')} <span class="text-error">*</span>
							</label>
							<input
								type="text"
								id="name"
								bind:value={location.name}
								class="input w-full"
								placeholder={$t('adventures.enter_location_name')}
								required
							/>
						</div>

						{#if !locationToEdit?.id && collection && !collection.audience?.is_owner}
							{@const collectionOwner = collection.collaborators?.find((c) => c.role === 'owner')}
							{#if collectionOwner}
								<p class="field-hint" data-testid="location-owner-hint">
									{$t('locations.owned_by_collection_owner', {
										values: {
											owner:
												[collectionOwner.first_name, collectionOwner.last_name]
													.filter(Boolean)
													.join(' ') || collectionOwner.username
										}
									})}
								</p>
							{/if}
						{/if}

						<!-- Category Field -->
						<div class="flex flex-col">
							<label class="field-label" for="category">
								{$t('adventures.category')}
							</label>
							<!-- Saved to the owner's category of that name, whoever picks it. -->
							<CategoryDropdown id="category" bind:selected_category={location.category} />
						</div>

						{#if offerCollection && ownCollections.length > 0}
							<div class="flex flex-col">
								<label class="field-label" for="add-to-collection">
									{$t('locations.add_to_collection_optional')}
								</label>
								<select
									id="add-to-collection"
									class="select select-bordered w-full"
									bind:value={pickedCollectionId}
								>
									<option value="">{$t('locations.no_collection')}</option>
									{#each ownCollections as c (c.id)}
										<option value={c.id}>{c.name}</option>
									{/each}
								</select>
							</div>
						{/if}

						<MoneyInput
							label={$t('adventures.expected_price')}
							value={moneyValue}
							{defaultCurrency}
							on:change={(event) => {
								location.price = event.detail.amount;
								location.price_currency = event.detail.currency || defaultCurrency;
							}}
						/>

						<!-- Rating Field -->
						<div class="flex flex-col">
							<span class="field-label">{$t('adventures.rating')}</span>
							<div
								class="flex items-center gap-4 p-3 bg-base-200/40 border border-base-300 rounded-lg"
							>
								<StarInput
									value={Number.isNaN(location.rating) ? null : location.rating}
									onchange={(value) => (location.rating = value ?? NaN)}
									label={$t('adventures.rating')}
									disabled={!!ratingFromVisits}
								/>
								{#if !Number.isNaN(location.rating) && !ratingFromVisits}
									<button
										type="button"
										class="btn btn-sm btn-error btn-outline gap-2"
										onclick={() => (location.rating = NaN)}
									>
										<ClearIcon class="w-4 h-4" />
										{$t('adventures.remove')}
									</button>
								{/if}
							</div>
							{#if ratingFromVisits}
								<p class="mt-1 text-xs text-base-content/60">
									{$t('adventures.location_rating_from_visits', {
										values: { average: ratingFromVisits.average }
									})}
								</p>
							{/if}
						</div>
					</div>

					<!-- Right Column -->
					<div class="space-y-4">
						<!-- Link Field -->
						<div class="flex flex-col">
							<label class="field-label" for="link">{$t('adventures.link')}</label>
							<input
								type="url"
								id="link"
								bind:this={linkInput}
								bind:value={location.link}
								oninput={() => (linkError = '')}
								class="input w-full"
								class:input-error={linkError}
								placeholder="https://example.com"
								aria-invalid={linkError ? 'true' : undefined}
								aria-describedby={linkError ? 'link-error' : undefined}
							/>
							{#if linkError}
								<p id="link-error" class="mt-1 text-sm text-error" role="alert">{linkError}</p>
							{/if}
						</div>

						<!-- Public Toggle -->
						<!-- The place's own flag. It does not follow any collection. -->
						{#if !ownerUser || (user && user.uuid == ownerUser.uuid)}
							<div class="flex flex-col">
								<label class="field-toggle" for="is_public">
									<input
										type="checkbox"
										class="toggle toggle-primary"
										id="is_public"
										bind:checked={location.is_public}
									/>
									<span>
										<span class="font-semibold text-base-content"
											>{$t('adventures.public_location')}</span
										>
										<p class="field-hint">
											{$t('adventures.public_location_profile_hint')}
										</p>
									</span>
								</label>
							</div>
						{:else}
							<!-- Puts the place on its owner's public profile, so it stays theirs. -->
							<p class="field-hint" data-testid="location-public-owner-only">
								{$t('locations.public_owner_only', {
									values: {
										owner:
											[ownerUser.first_name, ownerUser.last_name].filter(Boolean).join(' ') ||
											ownerUser.username
									}
								})}
							</p>
						{/if}

						<!-- Description Field -->
						<div class="flex flex-col">
							<label class="field-label" for="description">{$t('adventures.description')}</label>
							<MarkdownEditor
								id="description"
								bind:text={location.description}
								editor_height="h-32"
								enableFetch
								fetchName={location.name}
								fetchLang={$locale || 'en'}
							/>
						</div>
					</div>
				</div>
			</div>
		</div>

		<!-- Tags Section -->
		<div class="card bg-base-100 border border-base-300">
			<div class="card-body p-6">
				<div class="flex items-center gap-3 mb-6">
					<div class="p-2 bg-warning/10 rounded-lg">
						<CategoryIcon class="w-5 h-5 text-warning" />
					</div>
					<h2 class="text-xl font-bold">{$t('adventures.tags')} ({location.tags?.length || 0})</h2>
				</div>
				<div class="space-y-4">
					<input
						type="text"
						id="tags"
						name="tags"
						hidden
						bind:value={location.tags}
						class="input w-full"
					/>
					<TagComplete bind:tags={location.tags} />
				</div>
			</div>
		</div>

		<!-- Location Selection Section -->
		<div class="card bg-base-100 border border-base-300">
			<div class="card-body p-6">
				<div class="flex items-center gap-3 mb-6">
					<div class="p-2 bg-secondary/10 rounded-lg">
						<MapIcon class="w-5 h-5 text-secondary" />
					</div>
					<h2 class="text-xl font-bold">{$t('adventures.location_map')}</h2>
				</div>

				<LocationSearchMap
					{initialSelection}
					bind:isReverseGeocoding
					bind:displayName={location.location}
					basemapType={normalizeBasemapType(user?.map_style)}
					displayNamePosition="before"
					on:update={handleLocationUpdate}
					on:clear={handleLocationClear}
					on:initialized={handleMapInitialized}
				/>
			</div>
		</div>
	</div>

	<!-- Action Buttons -->
	<div
		class="shrink-0 border-t border-base-300 bg-base-100/90 backdrop-blur-lg px-4 md:px-6 py-3 space-y-2"
	>
		{#if !locationToEdit?.id && duplicates.visible}
			<DuplicateLocationPrompt
				matches={duplicates.matches}
				checking={duplicates.checking}
				{collection}
				onDifferent={duplicates.ignoreCurrent}
				onLinked={(linked) => dispatch('linked', { location: linked })}
				{onOpenExisting}
			/>
		{/if}
		<div class="flex gap-3 justify-end">
			<button class="btn btn-ghost gap-2" onclick={handleBack}>
				<ArrowLeftIcon class="w-5 h-5" />
				{$t('adventures.back')}
			</button>
			<button
				class="btn btn-primary gap-2"
				disabled={!location.name || isReverseGeocoding || isSaving}
				onclick={handleSave}
			>
				{#if isReverseGeocoding || isSaving}
					<span class="loading loading-spinner loading-sm"></span>
					{$t('adventures.processing')}...
				{:else}
					<SaveIcon class="w-5 h-5" />
					{$t('adventures.continue')}
				{/if}
			</button>
		</div>
	</div>
</div>
