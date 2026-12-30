<script lang="ts">
	import { createEventDispatcher, onDestroy, onMount, tick, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { linkLocationToCollection } from '#lib/collection-membership.js';
	import { formSnapshot } from '#lib/form-draft.js';
	import { LocationDuplicateChecker } from '#lib/location-duplicate-checker.svelte.js';
	import { saveLocation } from '#lib/location-save.js';
	import { enrichPlace, fillBlank } from '#lib/map/places.js';
	import { DEFAULT_CURRENCY, toMoneyValue } from '#lib/money.js';
	import { addToast } from '#lib/toasts.js';
	import type {
		Category,
		Collection,
		DuplicateLocationMatch,
		PlaceSearchResult,
		User
	} from '#lib/types.js';
	import CategoryDropdown from '../CategoryDropdown.svelte';
	import MarkdownEditor from '../MarkdownEditor.svelte';
	import TagComplete from '../TagComplete.svelte';
	import BookingFields from '../shared/BookingFields.svelte';
	import DialogBody from '../shared/DialogBody.svelte';
	import EditorActions from '../shared/EditorActions.svelte';
	import EditorSection from '../shared/EditorSection.svelte';
	import NameField from '../shared/NameField.svelte';
	import PlaceField from '../shared/PlaceField.svelte';
	import DuplicateLocationPrompt from './DuplicateLocationPrompt.svelte';
	import InfoIcon from '~icons/mdi/information-outline';
	import NotesIcon from '~icons/mdi/text';
	import PriceIcon from '~icons/mdi/cash';

	const dispatch = createEventDispatcher();

	function toFiniteNumber(value: unknown): number | null {
		if (value === null || value === undefined) {
			return null;
		}
		const parsed = Number(value);
		return Number.isFinite(parsed) ? parsed : null;
	}

	interface Props {
		/** What is edited: without an id it is created on saving. */
		initialLocation: any;
		currentUser?: User | null;
		collection?: Collection | null;
		/** Being added: the next step follows. Otherwise saving is all there is. */
		isNew: boolean;
		/** Where the map opens without a point: around these. */
		near?: [lng: number, lat: number][];
		/** Another place was picked: the photos known for it. */
		onPhotosFound?: (photos: string[]) => void;
		/** "Open existing" on the duplicate prompt (the modal closes first). */
		onOpenExisting?: (match: DuplicateLocationMatch) => void;
	}

	let {
		initialLocation,
		currentUser = null,
		collection = null,
		isNew,
		near = [],
		onPhotosFound,
		onOpenExisting
	}: Props = $props();

	const defaultCurrency = $derived(currentUser?.default_currency || DEFAULT_CURRENCY);
	const initial = untrack(() => initialLocation);
	const [lat, lng] = [toFiniteNumber(initial.latitude), toFiniteNumber(initial.longitude)];
	const price = toMoneyValue(
		initial.price,
		initial.price_currency,
		untrack(() => defaultCurrency)
	);
	const location = $state({
		name: (initial.name || '') as string,
		category: (initial.category?.id || initial.category?.name
			? initial.category
			: null) as Category | null,
		rating: (initial.rating || NaN) as number,
		price: price.amount,
		price_currency: price.currency as string | null,
		is_public: Boolean(initial.is_public),
		link: (initial.link || '') as string,
		description: (initial.description || '') as string,
		// Both or neither: half a point is no place on the map.
		latitude: lat !== null && lng !== null ? lat : null,
		longitude: lat !== null && lng !== null ? lng : null,
		location: (initial.location || '') as string,
		tags: [...(initial.tags ?? [])] as string[]
	});
	const ownerUser: User | null = initial.user || null;

	let isSaving = $state(false);
	let isLocating = $state(false);
	// The name is marked once saving without it was tried.
	let showMissing = $state(false);
	let nameField: NameField | null = $state(null);
	let extras: BookingFields | null = $state(null);
	const duplicates = new LocationDuplicateChecker();

	// A new location made outside any trip can be dropped into one of your collections as it is saved.
	const offerCollection = $derived(!collection && !initialLocation?.id);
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

	// Once a visit is rated, the location shows their average: its own rating is kept but not set here.
	const ratingFromVisits = $derived(
		initialLocation?.rating_summary?.count ? initialLocation.rating_summary : null
	);

	$effect(() => {
		if (initialLocation?.id) {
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

	// What the form held when it opened, or when it was last saved.
	let savedFields: string | null = null;

	function draftFields() {
		return {
			...location,
			category: location.category?.id || location.category?.name || '',
			price_currency: location.price === null ? null : location.price_currency
		};
	}

	export function isDirty(): boolean {
		return savedFields !== null && formSnapshot(draftFields()) !== savedFields;
	}

	// Only the point was known: what is found for it is not an edit.
	function handlePlaceFilled() {
		if (savedFields === null) return;
		const { name, location: area, latitude, longitude } = draftFields();
		savedFields = formSnapshot({
			...JSON.parse(savedFields),
			...(isNew ? { name } : {}),
			location: area,
			latitude,
			longitude
		});
	}

	onMount(() => {
		void tick().then(() => (savedFields = formSnapshot(draftFields())));
	});

	// What the last pick filled in: the next one may replace that, never what was typed.
	const filled = { description: '', link: '' };
	// Only the latest pick may fill them.
	let latestPick = 0;

	async function handlePicked(place: PlaceSearchResult | undefined, onOpen: boolean) {
		const mine = ++latestPick;
		if (isNew) {
			// It came with photos: the ones of the place, or picked for it.
			if (onOpen && initialLocation.images?.length) return;
			onPhotosFound?.(place?.photos ?? []);
			// Google's come along with the search, those of the map with the details.
			if (!place?.osm_id || place.place_id) return;
			const { photos } = await enrichPlace(place);
			if (mine === latestPick) onPhotosFound?.(photos ?? []);
			return;
		}
		// Opening the editor is not picking a place.
		if (onOpen) return;
		const fields = ['description', 'link'] as const;
		// Both hold the person's own text: nothing to look up.
		if (fields.every((field) => fillBlank(location[field], filled[field], ''))) return;
		const details = place && (await enrichPlace(place));
		if (mine !== latestPick) return;
		const found = {
			description: details?.description,
			link: details?.website || details?.google_maps_url
		};
		for (const field of fields) {
			const next = fillBlank(location[field], filled[field], found[field]);
			if (next !== location[field]) location[field] = filled[field] = next;
		}
	}

	async function handleSave() {
		// Prevent double-clicks while saving
		if (isSaving) return;
		if (!location.name.trim()) {
			showMissing = true;
			nameField?.focus();
			return;
		}
		const link = extras?.checkedLink();
		if (link === undefined) return;

		isSaving = true;
		try {
			const id = initialLocation.id;
			const saved = await saveLocation({
				location: { ...$state.snapshot(location), link } as Parameters<
					typeof saveLocation
				>[0]['location'],
				locationToEdit: id ? { id } : null,
				collectionId: collection?.id || null,
				defaultCurrency
			});
			location.link = saved.link || '';
			if (pickedCollectionId) await linkPickedCollection(saved.id);
			savedFields = formSnapshot(draftFields());
			dispatch('save', { ...saved, rating: saved.rating ?? NaN });
		} catch (error) {
			addToast('error', error instanceof Error ? error.message : $t('locations.save_failed'));
		} finally {
			isSaving = false;
		}
	}
</script>

<DialogBody>
	<div class="space-y-4">
		<PlaceField
			label={$t('adventures.location')}
			placeholder="Lincoln, New Hampshire, US"
			bind:address={location.location}
			bind:name={location.name}
			bind:latitude={location.latitude}
			bind:longitude={location.longitude}
			nameWasFound={isNew}
			bind:locating={isLocating}
			basemapType={normalizeBasemapType(currentUser?.map_style)}
			{near}
			onFilled={handlePlaceFilled}
			onPicked={handlePicked}
		/>

		<div class="grid items-start gap-4 lg:grid-cols-2">
			<EditorSection title={$t('adventures.basic_information')} icon={InfoIcon}>
				<NameField
					bind:this={nameField}
					bind:value={location.name}
					placeholder={$t('adventures.enter_location_name')}
					{showMissing}
				/>
				{#if !initialLocation?.id && collection && !collection.audience?.is_owner}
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

				<div>
					<label class="field-label" for="category">{$t('adventures.category')}</label>
					<!-- Saved to the owner's category of that name, whoever picks it. -->
					<CategoryDropdown id="category" bind:selected_category={location.category} />
				</div>

				<div>
					<span class="field-label">{$t('adventures.tags')}</span>
					<TagComplete bind:tags={location.tags} />
				</div>

				{#if offerCollection && ownCollections.length > 0}
					<div>
						<label class="field-label" for="add-to-collection">
							{$t('locations.add_to_collection_optional')}
						</label>
						<select id="add-to-collection" class="select w-full" bind:value={pickedCollectionId}>
							<option value="">{$t('locations.no_collection')}</option>
							{#each ownCollections as c (c.id)}
								<option value={c.id}>{c.name}</option>
							{/each}
						</select>
					</div>
				{/if}

				<!-- Public Toggle -->
				<!-- The place's own flag. It does not follow any collection. -->
				{#if !ownerUser || currentUser?.uuid === ownerUser.uuid}
					<div class="flex flex-col">
						<label class="field-toggle" for="is_public">
							<input
								type="checkbox"
								class="toggle toggle-primary toggle-sm"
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
			</EditorSection>

			<BookingFields
				bind:this={extras}
				title={$t('locations.price_link_rating')}
				icon={PriceIcon}
				priceLabel={$t('adventures.expected_price')}
				bind:price={location.price}
				bind:currency={location.price_currency}
				preferredCurrency={defaultCurrency}
				bind:link={location.link}
				bind:rating={location.rating}
				ratingNote={ratingFromVisits &&
					$t('adventures.location_rating_from_visits', {
						values: { average: ratingFromVisits.average }
					})}
			/>
		</div>

		<EditorSection title={$t('adventures.description')} icon={NotesIcon}>
			<MarkdownEditor
				id="description"
				label={$t('adventures.description')}
				bind:text={location.description}
				editor_height="h-32"
				enableFetch
				fetchName={location.name}
				fetchLang={$locale || 'en'}
			/>
		</EditorSection>
	</div>

	{#snippet footer()}
		{#if !initialLocation?.id && duplicates.visible}
			<div class="basis-full!">
				<DuplicateLocationPrompt
					matches={duplicates.matches}
					checking={duplicates.checking}
					{collection}
					onDifferent={duplicates.ignoreCurrent}
					onLinked={(linked) => dispatch('linked', { location: linked })}
					{onOpenExisting}
				/>
			</div>
		{/if}
		<EditorActions
			{isNew}
			canGoBack={isNew && !initialLocation?.id}
			saving={isSaving}
			locating={isLocating}
			onBack={() => dispatch('back')}
			onSave={handleSave}
		/>
	{/snippet}
</DialogBody>
