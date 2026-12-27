<script lang="ts">
	import { apiErrorMessage } from '#lib/api/index.js';
	import { run } from 'svelte/legacy';

	import { createEventDispatcher, onMount, tick, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import {
		updateLocalDate,
		updateUTCDate,
		validateLocalRange,
		toDateOnlyLocal,
		toTimedLocalDefault,
		defaultLodgingCheckOut,
		LODGING_CHECK_IN_CLOCK,
		LODGING_CHECK_OUT_CLOCK
	} from '#lib/dateUtils.js';
	import type { Collection, Lodging } from '#lib/types.js';
	import PlaceField from '../shared/PlaceField.svelte';

	// Icons
	import BedIcon from '~icons/mdi/bed';
	import NotesIcon from '~icons/mdi/text';
	import DialogBody from '../shared/DialogBody.svelte';
	import EditorSection from '../shared/EditorSection.svelte';
	import NameField from '../shared/NameField.svelte';
	import DateRangeFields from '../shared/DateRangeFields.svelte';
	import BookingFields from '../shared/BookingFields.svelte';
	import EditorActions from '../shared/EditorActions.svelte';
	import type { Category, User } from '#lib/types.js';
	import MarkdownEditor from '../MarkdownEditor.svelte';
	import TimezoneSelector from '../TimezoneSelector.svelte';
	import { defaultTimezone } from '#lib/dateUtils.js';
	import { DEFAULT_CURRENCY, normalizeMoneyPayload, toMoneyValue } from '#lib/money.js';
	import { normalizeBasemapType } from '#lib';
	// @ts-ignore
	import { DateTime } from 'luxon';
	import { isAllDayEntry } from '#lib';
	import { addToast } from '#lib/toasts.js';
	import { formSnapshot } from '#lib/form-draft.js';

	const dispatch = createEventDispatcher();

	let isSaving = $state(false);
	let isReverseGeocoding = $state(false);

	interface Props {
		// Props (would be passed in from parent component)
		initialLodging?: any;
		currentUser?: any;
		editingLodging?: any;
		collection?: Collection | null;
		/** Being added: the next step follows. Otherwise saving is all there is. */
		isNew?: boolean;
		/** Where the map opens without a point: around these. */
		near?: [lng: number, lat: number][];
		initialVisitDate?: string | null; // Used to pre-fill visit date when adding from itinerary planner
	}

	let {
		initialLodging = null,
		currentUser = null,
		editingLodging = $bindable(null),
		collection = null,
		isNew = true,
		near = [],
		initialVisitDate = null
	}: Props = $props();

	const initial = untrack(() => initialLodging);
	// Form data properties
	let lodging: {
		name: string;
		type: string;
		description: string;
		rating: number;
		link: string;
		check_in: string | null;
		check_out: string | null;
		timezone: string | null;
		reservation_number: string | null;
		price: number | null;
		price_currency: string | null;
		latitude: number | null;
		longitude: number | null;
		location: string;
		category?: Category | null;
		collection?: string;
		is_public?: boolean;
	} = $state({
		name: initial?.name || '',
		type: '',
		description: '',
		rating: NaN,
		link: '',
		check_in: null,
		check_out: null,
		timezone: null,
		reservation_number: null,
		price: null,
		price_currency: DEFAULT_CURRENCY,
		latitude: initial?.latitude && initial?.longitude ? Number(initial.latitude) : null,
		longitude: initial?.latitude && initial?.longitude ? Number(initial.longitude) : null,
		location: initial?.location || '',
		category: null,
		collection: undefined,
		is_public: true
	});

	let collectionId = $derived(collection?.id);

	// New stays start in the trip's time zone (#653, #801); editing keeps the stay's own.
	let selectedTimezone: string = $state(defaultTimezone(untrack(() => collection)));
	let localStartDate: string = $state('');
	let localEndDate: string = $state('');
	let allDay: boolean = $state(true);

	let user: User | null = $state(null);
	let lodgingToEdit: Lodging | null = $state(null);
	let ownerUser: User | null = null;
	// Decided from what is entered now, so any edit (either date, the zone, All Day) can clear it.
	const dateError = $derived(
		validateLocalRange({
			start: localStartDate,
			end: localEndDate,
			startZone: selectedTimezone,
			endZone: selectedTimezone,
			allDay
		})
	);
	let preferredCurrency: string = $state(DEFAULT_CURRENCY);

	run(() => {
		user = currentUser;
	});
	run(() => {
		lodgingToEdit = editingLodging;
	});
	// Only assign a timezone when this is a timed stay. Keep timezone null for all-day entries.
	run(() => {
		lodging.timezone = allDay ? null : selectedTimezone;
	});
	run(() => {
		preferredCurrency = user?.default_currency || DEFAULT_CURRENCY;
	});
	run(() => {
		const isNewLodging = !(initialLodging && initialLodging.id);
		const isEditing = Boolean(editingLodging && editingLodging.id);
		if (isNewLodging && !isEditing && lodging.price_currency === DEFAULT_CURRENCY) {
			lodging.price_currency = preferredCurrency;
		}
	});
	function handleAllDayToggle(event: Event) {
		const nextAllDay = (event.currentTarget as HTMLInputElement).checked;

		if (nextAllDay) {
			localStartDate = toDateOnlyLocal(localStartDate);
			localEndDate = toDateOnlyLocal(localEndDate);
			lodging.timezone = null;
		} else {
			// Hotel hours (Q30): in at 3 PM, out at 11 AM.
			localStartDate = toTimedLocalDefault(localStartDate, false, LODGING_CHECK_IN_CLOCK);
			localEndDate = toTimedLocalDefault(localEndDate, true, LODGING_CHECK_OUT_CLOCK);
			lodging.timezone = selectedTimezone;
		}

		allDay = nextAllDay;
		syncAndValidateDates(false);
	}

	function handleLocalDateChange() {
		syncAndValidateDates(false);
	}

	// Entering a start date fills in a default end date (same logic as save).
	function handleStartDateChange() {
		syncAndValidateDates(true);
	}

	// Copies the entered dates onto the stay (filling a missing check-out when asked). Never changes
	// an entered end; returns whether the dates may be saved.
	function syncAndValidateDates(autoFillEnd: boolean): boolean {
		lodging.check_in = localStartDate
			? updateUTCDate({ localDate: localStartDate, timezone: selectedTimezone, allDay }).utcDate
			: null;
		lodging.check_out = localEndDate
			? updateUTCDate({ localDate: localEndDate, timezone: selectedTimezone, allDay }).utcDate
			: null;

		if (!localEndDate && localStartDate && autoFillEnd) {
			// The next morning at hotel check-out time, or the next day for an all-day stay.
			const defaultEnd = defaultLodgingCheckOut(localStartDate, allDay);
			if (defaultEnd) {
				localEndDate = defaultEnd;
				lodging.check_out = updateUTCDate({
					localDate: defaultEnd,
					timezone: selectedTimezone,
					allDay
				}).utcDate;
			}
		}

		return !dateError;
	}

	async function handleSave() {
		if (!lodging.name || !lodging.type) {
			showMissing = true;
			(lodging.name ? typeInput : nameField)?.focus();
			return;
		}

		// Prevent double-clicks while saving
		if (isSaving) return;

		// Ensure timezone is only persisted for timed stays
		lodging.timezone = allDay ? null : selectedTimezone;

		if (!syncAndValidateDates(true)) {
			document.getElementById('check-out')?.focus();
			return;
		}

		// round latitude and longitude to 6 decimal places
		if (lodging.latitude !== null && typeof lodging.latitude === 'number') {
			lodging.latitude = parseFloat(lodging.latitude.toFixed(6));
		}
		if (lodging.longitude !== null && typeof lodging.longitude === 'number') {
			lodging.longitude = parseFloat(lodging.longitude.toFixed(6));
		}
		if (collectionId) {
			lodging.collection = collectionId;
		}

		// Build payload and avoid sending an empty `collection` array when editing
		let payload: any = { ...lodging };

		// Normalize price and currency consistently, but send explicit nulls when cleared
		if (lodging.price === null) {
			payload.price = null;
			payload.price_currency = null;
		} else {
			payload = normalizeMoneyPayload(payload, 'price', 'price_currency', preferredCurrency);
		}

		const link = booking?.checkedLink();
		if (link === undefined) return;
		payload.link = link;

		isSaving = true;

		try {
			const persistedId =
				(lodgingToEdit && lodgingToEdit.id) || (lodging as { id?: string }).id || null;

			// If we're editing and the original location had collection, but the form's collection
			// is empty (i.e. user didn't modify collection), omit collection from payload so the
			// server doesn't clear them unintentionally.
			if (persistedId) {
				if (
					(!payload.collection || payload.collection.length === 0) &&
					lodgingToEdit?.collection &&
					lodgingToEdit.collection.length > 0
				) {
					delete payload.collection;
				}

				let res = await fetch(`/api/lodgings/${persistedId}`, {
					method: 'PATCH',
					headers: {
						'Content-Type': 'application/json'
					},
					body: JSON.stringify(payload)
				});

				if (!res.ok) {
					const errorData = await res.json().catch(() => null);
					const errorMsg = apiErrorMessage(errorData, `Server error (${res.status})`);
					addToast('error', errorMsg);
					return;
				}

				let updatedLocation = await res.json();
				lodging = updatedLocation;
			} else {
				let res = await fetch(`/api/lodgings/`, {
					method: 'POST',
					headers: {
						'Content-Type': 'application/json'
					},
					body: JSON.stringify(payload)
				});

				if (!res.ok) {
					const errorData = await res.json().catch(() => null);
					const errorMsg = apiErrorMessage(errorData, `Server error (${res.status})`);
					addToast('error', errorMsg);
					return;
				}

				let newLodging = await res.json();
				lodging = newLodging;
			}

			savedFields = formSnapshot(draftFields());
			dispatch('save', {
				...lodging
			});
		} catch (err) {
			console.error('Error saving lodging:', err);
			addToast('error', $t('lodging.save_failed') || 'Failed to save lodging. Please try again.');
		} finally {
			isSaving = false;
		}
	}

	// Name and type are marked once saving without them was tried.
	let showMissing = $state(false);
	let nameField: NameField | null = $state(null);
	let booking: BookingFields | null = $state(null);
	let typeInput: HTMLSelectElement | undefined = $state();

	// What the form held when it opened, or when it was last saved.
	let savedFields: string | null = null;

	function draftFields() {
		return {
			name: lodging.name,
			type: lodging.type,
			description: lodging.description,
			link: lodging.link,
			rating: lodging.rating,
			price: lodging.price,
			currency: lodging.price === null ? null : lodging.price_currency,
			allDay,
			start: localStartDate,
			end: localEndDate,
			zone: selectedTimezone,
			reservation_number: lodging.reservation_number,
			location: lodging.location,
			latitude: lodging.latitude && Number(lodging.latitude),
			longitude: lodging.longitude && Number(lodging.longitude)
		};
	}

	export function isDirty(): boolean {
		return savedFields !== null && formSnapshot(draftFields()) !== savedFields;
	}

	// Only the point was known: what is found for it is not an edit.
	function handlePlaceFilled() {
		if (savedFields === null) return;
		const { name, location, latitude, longitude } = draftFields();
		savedFields = formSnapshot({
			...JSON.parse(savedFields),
			...(isNew ? { name } : {}),
			location,
			latitude,
			longitude
		});
	}

	function handleBack() {
		dispatch('back');
	}

	onMount(() => {
		// Prefer lodging timezone if present, otherwise keep current selection
		if (initialLodging?.timezone) {
			selectedTimezone = initialLodging.timezone;
		}

		// Determine if existing dates are all-day using shared helper
		if (initialLodging?.check_in) {
			allDay = isAllDayEntry(initialLodging.check_in, initialLodging.timezone);
		}

		// Keep lodging.timezone null for all-day entries, otherwise use selectedTimezone
		lodging.timezone = allDay ? null : selectedTimezone;

		// Convert UTC dates to local display, respecting all-day formatting
		if (initialLodging?.check_in) {
			if (allDay) {
				localStartDate = initialLodging.check_in.split('T')[0];
			} else {
				const result = updateLocalDate({
					utcDate: initialLodging.check_in,
					timezone: selectedTimezone
				});
				localStartDate = result.localDate;
			}
		}
		if (initialLodging?.check_out) {
			if (allDay) {
				localEndDate = initialLodging.check_out.split('T')[0];
			} else {
				const result = updateLocalDate({
					utcDate: initialLodging.check_out,
					timezone: selectedTimezone
				});
				localEndDate = result.localDate;
			}
		}

		if (initialLodging && typeof initialLodging === 'object') {
			// Populate all fields from initialLodging
			lodging.type = initialLodging.type || '';
			lodging.link = initialLodging.link || '';
			lodging.description = initialLodging.description || '';
			lodging.rating = initialLodging.rating ?? NaN;
			lodging.is_public = initialLodging.is_public ?? true;
			lodging.reservation_number = initialLodging.reservation_number || null;
			const money = toMoneyValue(
				initialLodging.price,
				initialLodging.price_currency,
				preferredCurrency
			);
			lodging.price = money.amount;
			lodging.price_currency = money.currency || preferredCurrency;

			if (initialLodging.user) {
				ownerUser = initialLodging.user;
			}
		}

		// If adding from itinerary, pre-fill all-day stay with next-day checkout
		if (!initialLodging?.check_in && initialVisitDate && !localStartDate) {
			const start = DateTime.fromISO(initialVisitDate, { zone: 'UTC' });
			if (start.isValid) {
				allDay = true;
				localStartDate = start.toISODate() || '';
				localEndDate = defaultLodgingCheckOut(localStartDate, true);

				syncAndValidateDates(false);
			}
		}

		// Once the map has shown the saved place: what it fills in on opening is not an edit.
		void tick().then(() => (savedFields = formSnapshot(draftFields())));
	});
</script>

<DialogBody>
	<div class="space-y-4">
		<PlaceField
			label={$t('lodging.address')}
			placeholder={$t('lodging.enter_address')}
			bind:address={lodging.location}
			bind:name={lodging.name}
			bind:latitude={lodging.latitude}
			bind:longitude={lodging.longitude}
			nameWasFound={isNew}
			exact
			bind:locating={isReverseGeocoding}
			basemapType={normalizeBasemapType(user?.map_style)}
			{near}
			onFilled={handlePlaceFilled}
		/>

		<div class="grid items-start gap-4 lg:grid-cols-2">
			<EditorSection title={$t('lodging.stay')} icon={BedIcon}>
				<NameField
					bind:this={nameField}
					bind:value={lodging.name}
					placeholder={$t('lodging.enter_lodging_name')}
					{showMissing}
				/>

				<div>
					<label class="field-label" for="type"
						>{$t('transportation.type')} <span class="text-error">*</span></label
					>
					<select
						class={['select w-full', showMissing && !lodging.type && 'select-error']}
						name="type"
						id="type"
						bind:this={typeInput}
						bind:value={lodging.type}
						aria-invalid={showMissing && !lodging.type ? 'true' : undefined}
						aria-describedby={showMissing && !lodging.type ? 'type-error' : undefined}
						required
					>
						<option disabled value="">{$t('transportation.select_type')}</option>
						<option value="hotel">{$t('lodging.hotel')}</option>
						<option value="hostel">{$t('lodging.hostel')}</option>
						<option value="resort">{$t('lodging.resort')}</option>
						<option value="bnb">{$t('lodging.bnb')}</option>
						<option value="campground">{$t('lodging.campground')}</option>
						<option value="cabin">{$t('lodging.cabin')}</option>
						<option value="apartment">{$t('lodging.apartment')}</option>
						<option value="house">{$t('lodging.house')}</option>
						<option value="villa">{$t('lodging.villa')}</option>
						<option value="motel">{$t('lodging.motel')}</option>
						<option value="other">{$t('lodging.other')}</option>
					</select>
					{#if showMissing && !lodging.type}
						<p id="type-error" class="mt-1 text-sm text-error" role="alert">
							{$t('lodging.type_required')}
						</p>
					{/if}
				</div>

				<DateRangeFields
					bind:start={localStartDate}
					bind:end={localEndDate}
					startField={{
						id: 'check-in',
						label: $t('adventures.check_in'),
						defaultTime: LODGING_CHECK_IN_CLOCK,
						onchange: handleStartDateChange
					}}
					endField={{
						id: 'check-out',
						label: $t('adventures.check_out'),
						defaultTime: LODGING_CHECK_OUT_CLOCK,
						onchange: handleLocalDateChange
					}}
					{allDay}
					onAllDay={handleAllDayToggle}
					error={dateError}
					{collection}
				>
					<TimezoneSelector bind:selectedTimezone />
				</DateRangeFields>
			</EditorSection>

			<BookingFields
				bind:this={booking}
				bind:number={lodging.reservation_number}
				numberLabel={$t('lodging.reservation_number')}
				numberPlaceholder={$t('lodging.enter_reservation_number')}
				bind:price={lodging.price}
				bind:currency={lodging.price_currency}
				{preferredCurrency}
				bind:link={lodging.link}
				bind:rating={lodging.rating}
			/>
		</div>

		<EditorSection title={$t('adventures.description')} icon={NotesIcon}>
			<MarkdownEditor
				id="description"
				label={$t('adventures.description')}
				bind:text={lodging.description}
				editor_height="h-32"
				enableFetch
				fetchName={lodging.name}
				fetchLang={$locale || 'en'}
				fetchDisabled={!lodging.name || !lodging.type}
			/>
		</EditorSection>
	</div>

	{#snippet footer()}
		<EditorActions
			{isNew}
			canGoBack={isNew && !lodgingToEdit?.id}
			saving={isSaving}
			locating={isReverseGeocoding}
			onBack={handleBack}
			onSave={handleSave}
		/>
	{/snippet}
</DialogBody>
