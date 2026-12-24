<script lang="ts">
	import { run } from 'svelte/legacy';

	import { createEventDispatcher, onMount, tick, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import {
		updateLocalDate,
		updateUTCDate,
		validateLocalRange,
		toDateOnlyLocal,
		toTimedLocalDefault
	} from '#lib/dateUtils.js';
	import type { Collection, Lodging, Transportation, MoneyValue } from '#lib/types.js';
	import LocationSearchMap from '../shared/LocationSearchMap.svelte';

	// Icons
	import MapIcon from '~icons/mdi/map';
	import ClearIcon from '~icons/mdi/close';
	import InfoIcon from '~icons/mdi/information';
	import ArrowLeftIcon from '~icons/mdi/arrow-left';
	import SaveIcon from '~icons/mdi/content-save';
	import type { Category, User } from '#lib/types.js';
	import { TRANSPORTATION_TYPES_ICONS } from '#lib';
	import MarkdownEditor from '../MarkdownEditor.svelte';
	import TimezoneSelector from '../TimezoneSelector.svelte';
	import { defaultTimezone, defaultTransportEnd } from '#lib/dateUtils.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { addToast } from '#lib/toasts.js';
	import { formSnapshot } from '#lib/form-draft.js';
	import { normalizeLink } from '#lib/location-save.js';
	import MoneyInput from '../shared/MoneyInput.svelte';
	import DateInput from '../shared/DateInput.svelte';
	import { DEFAULT_CURRENCY, normalizeMoneyPayload, toMoneyValue } from '#lib/money.js';
	import { normalizeBasemapType } from '#lib';
	// @ts-ignore
	import { DateTime } from 'luxon';
	import { isAllDayEntry } from '#lib';

	const dispatch = createEventDispatcher();

	let isReverseGeocoding = $state(false);
	let airportMode = $state(false);
	let previousTransportationType: string | null = $state(null);

	let initialSelection: {
		name: string;
		lat: number;
		lng: number;
		location: string;
		category?: any;
	} | null = null;

	interface Props {
		// Props (would be passed in from parent component)
		initialTransportation?: any;
		currentUser?: any;
		editingTransportation?: any;
		collection?: Collection | null;
		initialVisitDate?: string | null; // Used to pre-fill visit date when adding from itinerary planner
	}

	let {
		initialTransportation = null,
		currentUser = null,
		editingTransportation = $bindable(null),
		collection = null,
		initialVisitDate = null
	}: Props = $props();

	// Form data properties
	let transportation: any = $state({
		name: '',
		type: '',
		description: '',
		rating: NaN,
		link: '',
		date: null,
		end_date: null,
		start_timezone: null,
		end_timezone: null,
		flight_number: null,
		from_location: null,
		to_location: null,
		origin_latitude: null,
		origin_longitude: null,
		destination_latitude: null,
		destination_longitude: null,
		start_code: null,
		end_code: null,
		distance: null,
		collection: undefined,
		is_public: true,
		price: null,
		price_currency: DEFAULT_CURRENCY
	});

	let collectionId = $derived(collection?.id);

	// New journeys start in the trip's time zone (#653, #801); editing keeps the journey's own.
	const defaultZone = defaultTimezone(untrack(() => collection));
	let selectedStartTimezone: string = $state(defaultZone);
	let selectedEndTimezone: string = $state(defaultZone);
	let localStartDate: string = $state('');
	let localEndDate: string = $state('');
	let allDay: boolean = $state(true);
	let constrainDates: boolean = $state(true);
	let fullStartDate: string = $state('');
	let fullEndDate: string = $state('');
	let startCodeField: string = $state('');
	let endCodeField: string = $state('');

	let user: User | null = $state(null);
	let transportationToEdit: Transportation | null = $state(null);
	let ownerUser: User | null = null;
	// Decided from what is entered now, each end in its own zone, so any edit (a date, either zone,
	// All Day) can clear it: an arrival zone picked after the dates makes the range valid at once.
	const dateError = $derived(
		validateLocalRange({
			start: localStartDate,
			end: localEndDate,
			startZone: selectedStartTimezone || defaultZone,
			endZone: selectedEndTimezone || selectedStartTimezone || defaultZone,
			allDay
		})
	);
	let moneyValue: MoneyValue = $state({ amount: null, currency: DEFAULT_CURRENCY });
	let preferredCurrency: string = $state(DEFAULT_CURRENCY);

	run(() => {
		user = currentUser;
	});
	run(() => {
		transportationToEdit = editingTransportation;
	});
	// Set the full date range for constraining purposes (from collection)
	run(() => {
		if (collection && collection.start_date && collection.end_date) {
			fullStartDate = `${collection.start_date}T00:00`;
			fullEndDate = `${collection.end_date}T23:59`;
		}
	});
	// Only assign timezones when this is a timed transportation. Keep timezones null for all-day entries.
	run(() => {
		const departureZone = selectedStartTimezone || defaultZone;
		const arrivalZone = selectedEndTimezone || departureZone;
		transportation.start_timezone = allDay ? null : departureZone;
		transportation.end_timezone = allDay ? null : arrivalZone;
		preferredCurrency = user?.default_currency || DEFAULT_CURRENCY;
		const isNewTransportation = !(initialTransportation && initialTransportation.id);
		const isEditing = Boolean(editingTransportation && editingTransportation.id);
		if (isNewTransportation && !isEditing && transportation.price_currency === DEFAULT_CURRENCY) {
			transportation.price_currency = preferredCurrency;
		}
		moneyValue =
			transportation.price === null
				? { amount: null, currency: transportation.price_currency || preferredCurrency }
				: toMoneyValue(transportation.price, transportation.price_currency, preferredCurrency);
	});

	function handleStartCodeInput(value: string) {
		startCodeField = value;
		transportation.start_code = normalizeCode(value);
	}

	function handleEndCodeInput(value: string) {
		endCodeField = value;
		transportation.end_code = normalizeCode(value);
	}

	function handleStartCodeEvent(event: Event) {
		const target = event.target as HTMLInputElement;
		handleStartCodeInput(target?.value || '');
	}

	function handleEndCodeEvent(event: Event) {
		const target = event.target as HTMLInputElement;
		handleEndCodeInput(target?.value || '');
	}

	function normalizeCode(code: string | null): string | null {
		if (!code) return null;
		const trimmed = code.trim().toUpperCase();
		if (!trimmed) return null;
		return trimmed.slice(0, 5);
	}

	function clearAirportCodes() {
		startCodeField = '';
		endCodeField = '';
		transportation.start_code = null;
		transportation.end_code = null;
	}

	// Track previous airport mode to detect when user disables it
	let prevAirportMode = $state(false);
	run(() => {
		if (prevAirportMode !== airportMode) {
			prevAirportMode = airportMode;
			// When airport mode is disabled, clear airport codes
			if (!airportMode) {
				clearAirportCodes();
			}
		}
	});

	// Auto-enable airport mode only when transportation type CHANGES to plane
	// Do not continuously re-enable - respect user's manual toggle
	run(() => {
		if (transportation.type === 'plane' && previousTransportationType !== 'plane' && !airportMode) {
			previousTransportationType = transportation.type;
			airportMode = true;
		} else if (transportation.type !== previousTransportationType) {
			previousTransportationType = transportation.type;
		}
	});

	// Reactive constraints
	let constraintStartDate = $derived(
		allDay
			? fullStartDate && fullStartDate.includes('T')
				? fullStartDate.split('T')[0]
				: ''
			: fullStartDate || ''
	);
	let constraintEndDate = $derived(
		allDay
			? fullEndDate && fullEndDate.includes('T')
				? fullEndDate.split('T')[0]
				: ''
			: fullEndDate || ''
	);

	function handleTransportationUpdate(
		event: CustomEvent<{
			start: { name: string; lat: number; lng: number; location: string; code?: string | null };
			end: { name: string; lat: number; lng: number; location: string; code?: string | null };
		}>
	) {
		const { start, end } = event.detail;

		// Update from location - use name (e.g., "John F. Kennedy International Airport") not location (full address)
		transportation.from_location = start.name;
		transportation.origin_latitude = start.lat;
		transportation.origin_longitude = start.lng;
		transportation.start_code = normalizeCode(start.code || '');
		startCodeField = startCodeField || transportation.start_code || '';

		// Update to location - use name (e.g., "Zurich Airport") not location (full address)
		transportation.to_location = end.name;
		transportation.destination_latitude = end.lat;
		transportation.destination_longitude = end.lng;
		transportation.end_code = normalizeCode(end.code || '');
		endCodeField = endCodeField || transportation.end_code || '';

		// Update name if empty (use route)
		if (!transportation.name) {
			transportation.name = `${start.name} → ${end.name}`;
		}
	}

	function handleLocationClear() {
		transportation.from_location = null;
		transportation.to_location = null;
		transportation.origin_latitude = null;
		transportation.origin_longitude = null;
		transportation.destination_latitude = null;
		transportation.destination_longitude = null;
		transportation.start_code = null;
		transportation.end_code = null;
	}

	function handleAllDayToggle(event: Event) {
		const nextAllDay = (event.currentTarget as HTMLInputElement).checked;

		if (nextAllDay) {
			localStartDate = toDateOnlyLocal(localStartDate);
			localEndDate = toDateOnlyLocal(localEndDate);
			transportation.start_timezone = null;
			transportation.end_timezone = null;
		} else {
			localStartDate = toTimedLocalDefault(localStartDate);
			localEndDate = toTimedLocalDefault(localEndDate, true);
			selectedEndTimezone = selectedEndTimezone || selectedStartTimezone;
			transportation.start_timezone = selectedStartTimezone;
			transportation.end_timezone = selectedEndTimezone;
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

	function syncAndValidateDates(autoFillEnd: boolean): boolean {
		const departureZone = selectedStartTimezone || defaultZone;
		const arrivalZone = selectedEndTimezone || departureZone;

		transportation.date = localStartDate
			? updateUTCDate({ localDate: localStartDate, timezone: departureZone, allDay }).utcDate
			: null;
		transportation.end_date = localEndDate
			? updateUTCDate({ localDate: localEndDate, timezone: arrivalZone, allDay }).utcDate
			: null;

		if (!localEndDate && localStartDate && autoFillEnd) {
			// A new journey arrives on the day it leaves (T11), never before it leaves.
			const defaultEnd = defaultTransportEnd(localStartDate, allDay, departureZone, arrivalZone);
			if (defaultEnd) {
				localEndDate = defaultEnd;
				transportation.end_date = updateUTCDate({
					localDate: defaultEnd,
					timezone: arrivalZone,
					allDay
				}).utcDate;
			}
		}

		// An entered end is never changed here; the derived error refuses the save until it is fixed.
		return !dateError;
	}

	async function handleSave() {
		if (!transportation.name || !transportation.type) {
			return;
		}

		const departureZone = selectedStartTimezone || defaultZone;
		const arrivalZone = selectedEndTimezone || departureZone;

		// Ensure timezones are only persisted for timed transportation
		transportation.start_timezone = allDay ? null : departureZone;
		transportation.end_timezone = allDay ? null : arrivalZone;

		// Normalize codes before sending
		transportation.start_code = normalizeCode(startCodeField || transportation.start_code);
		transportation.end_code = normalizeCode(endCodeField || transportation.end_code);

		if (!syncAndValidateDates(true)) {
			return;
		}

		// round origin and destination coordinates to 6 decimal places
		if (
			transportation.origin_latitude !== null &&
			typeof transportation.origin_latitude === 'number'
		) {
			transportation.origin_latitude = parseFloat(transportation.origin_latitude.toFixed(6));
		}
		if (
			transportation.origin_longitude !== null &&
			typeof transportation.origin_longitude === 'number'
		) {
			transportation.origin_longitude = parseFloat(transportation.origin_longitude.toFixed(6));
		}
		if (
			transportation.destination_latitude !== null &&
			typeof transportation.destination_latitude === 'number'
		) {
			transportation.destination_latitude = parseFloat(
				transportation.destination_latitude.toFixed(6)
			);
		}
		if (
			transportation.destination_longitude !== null &&
			typeof transportation.destination_longitude === 'number'
		) {
			transportation.destination_longitude = parseFloat(
				transportation.destination_longitude.toFixed(6)
			);
		}
		if (collectionId) {
			transportation.collection = collectionId;
		}

		// Build payload and avoid sending an empty `collection` array when editing
		let payload: any = { ...transportation };

		// Normalize price and currency
		// Normalize price and currency consistently, but send explicit nulls when cleared
		if (transportation.price === null) {
			payload.price = null;
			payload.price_currency = null;
		} else {
			payload = normalizeMoneyPayload(payload, 'price', 'price_currency', preferredCurrency);
		}

		try {
			payload.link = normalizeLink(payload.link ?? '');
		} catch {
			linkError = $t('adventures.invalid_link');
			linkInput?.focus();
			return;
		}

		// If we're editing and the original location had collection, but the form's collection
		// is empty (i.e. user didn't modify collection), omit collection from payload so the
		// server doesn't clear them unintentionally.
		if (transportationToEdit && transportationToEdit.id) {
			if (
				(!payload.collection || payload.collection.length === 0) &&
				transportationToEdit.collection
			) {
				delete payload.collection;
			}
		}
		const url = transportationToEdit?.id
			? `/api/transportations/${transportationToEdit.id}`
			: `/api/transportations`;
		let res: Response;
		try {
			res = await fetch(url, {
				method: transportationToEdit?.id ? 'PATCH' : 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify(payload)
			});
		} catch {
			addToast('error', $t('transportation.save_failed'));
			return;
		}
		// A refused save keeps the form as it is and stays on this step.
		if (!res.ok) {
			const errorData = await res.json().catch(() => null);
			addToast('error', apiErrorMessage(errorData, $t('transportation.save_failed')));
			return;
		}
		transportation = await res.json();

		savedFields = formSnapshot(draftFields());
		dispatch('save', {
			...transportation
		});
	}

	let linkError = $state('');
	let linkInput: HTMLInputElement | undefined = $state();

	// What the form held when it opened, or when it was last saved.
	let savedFields: string | null = null;

	function draftFields() {
		return {
			name: transportation.name,
			type: transportation.type,
			description: transportation.description,
			link: transportation.link,
			rating: transportation.rating,
			price: transportation.price,
			currency: transportation.price === null ? null : transportation.price_currency,
			allDay,
			start: localStartDate,
			end: localEndDate,
			startZone: selectedStartTimezone,
			endZone: selectedEndTimezone,
			flight_number: transportation.flight_number,
			from: transportation.from_location,
			to: transportation.to_location,
			startCode: startCodeField,
			endCode: endCodeField
		};
	}

	export function isDirty(): boolean {
		return savedFields !== null && formSnapshot(draftFields()) !== savedFields;
	}

	function handleBack() {
		dispatch('back');
	}

	onMount(() => {
		// Prefer transportation-specific timezones if present, otherwise keep current selection
		if (initialTransportation?.start_timezone) {
			selectedStartTimezone = initialTransportation.start_timezone;
		}
		if (initialTransportation?.end_timezone) {
			selectedEndTimezone = initialTransportation.end_timezone;
		} else if (initialTransportation?.start_timezone) {
			selectedEndTimezone = initialTransportation.start_timezone;
		}

		// Determine if existing dates are all-day using shared helper
		if (initialTransportation?.date) {
			allDay = isAllDayEntry(initialTransportation.date, initialTransportation.start_timezone);
		}

		const departureZone = selectedStartTimezone || defaultZone;
		const arrivalZone = selectedEndTimezone || departureZone;

		// Keep transportation timezones null for all-day entries, otherwise use selected values
		transportation.start_timezone = allDay ? null : departureZone;
		transportation.end_timezone = allDay ? null : arrivalZone;

		// Convert UTC dates to local display, respecting all-day formatting
		if (initialTransportation?.date) {
			if (allDay) {
				localStartDate = initialTransportation.date.split('T')[0];
			} else {
				const result = updateLocalDate({
					utcDate: initialTransportation.date,
					timezone: departureZone
				});
				localStartDate = result.localDate;
			}
		}
		if (initialTransportation?.end_date) {
			if (allDay) {
				localEndDate = initialTransportation.end_date.split('T')[0];
			} else {
				const result = updateLocalDate({
					utcDate: initialTransportation.end_date,
					timezone: arrivalZone
				});
				localEndDate = result.localDate;
			}
		}

		if (initialTransportation && typeof initialTransportation === 'object') {
			// Populate all fields from initialTransportation
			transportation.name = initialTransportation.name || '';
			transportation.type = initialTransportation.type || '';
			transportation.link = initialTransportation.link || '';
			transportation.description = initialTransportation.description || '';
			transportation.rating = initialTransportation.rating ?? NaN;
			transportation.is_public = initialTransportation.is_public ?? true;
			transportation.flight_number = initialTransportation.flight_number || null;
			transportation.start_code = initialTransportation.start_code || null;
			transportation.end_code = initialTransportation.end_code || null;
			transportation.distance = initialTransportation.distance || null;
			transportation.price = initialTransportation.price
				? Number(initialTransportation.price)
				: null;
			transportation.price_currency = initialTransportation.price_currency || preferredCurrency;
			moneyValue = toMoneyValue(
				transportation.price,
				transportation.price_currency,
				preferredCurrency
			);

			// Populate origin/destination data
			transportation.from_location = initialTransportation.from_location || null;
			transportation.to_location = initialTransportation.to_location || null;
			transportation.origin_latitude = initialTransportation.origin_latitude || null;
			transportation.origin_longitude = initialTransportation.origin_longitude || null;
			transportation.destination_latitude = initialTransportation.destination_latitude || null;
			transportation.destination_longitude = initialTransportation.destination_longitude || null;
			startCodeField = transportation.start_code || '';
			endCodeField = transportation.end_code || '';

			if (initialTransportation.user) {
				ownerUser = initialTransportation.user;
			}
		}

		// Adding from the itinerary: an all-day journey on that day, arriving the same day (T11).
		if (!initialTransportation?.date && initialVisitDate && !localStartDate) {
			const start = DateTime.fromISO(initialVisitDate, { zone: 'UTC' });
			if (start.isValid) {
				allDay = true;
				localStartDate = start.toISODate() || '';
				localEndDate = localStartDate;

				syncAndValidateDates(false);
			}
		}

		// Once the map has shown the saved place: what it fills in on opening is not an edit.
		void tick().then(() => (savedFields = formSnapshot(draftFields())));
	});
</script>

<div
	class="h-full min-h-0 flex flex-col bg-gradient-to-br from-base-200/30 via-base-100 to-primary/5"
>
	<div class="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 py-4 md:py-5">
		<div class="max-w-full mx-auto space-y-6">
			<!-- Location Search & Map Section - FIRST! -->
			<div class="card bg-base-100 border border-base-300 shadow-lg">
				<div class="card-body p-6">
					<div class="flex items-center gap-3 mb-6">
						<div class="p-2 bg-secondary/10 rounded-lg">
							<MapIcon class="w-5 h-5 text-secondary" />
						</div>
						<div>
							<h2 class="text-xl font-bold">{$t('adventures.location_map')}</h2>
						</div>
					</div>

					<LocationSearchMap
						bind:isReverseGeocoding
						basemapType={normalizeBasemapType(user?.map_style)}
						transportationMode={true}
						bind:airportMode
						showDisplayNameInput={false}
						initialStartLocation={initialTransportation?.origin_latitude &&
						initialTransportation?.origin_longitude
							? {
									name: initialTransportation.from_location || '',
									lat: Number(initialTransportation.origin_latitude),
									lng: Number(initialTransportation.origin_longitude),
									location: initialTransportation.from_location || ''
								}
							: null}
						initialEndLocation={initialTransportation?.destination_latitude &&
						initialTransportation?.destination_longitude
							? {
									name: initialTransportation.to_location || '',
									lat: Number(initialTransportation.destination_latitude),
									lng: Number(initialTransportation.destination_longitude),
									location: initialTransportation.to_location || ''
								}
							: null}
						initialStartCode={initialTransportation?.start_code || null}
						initialEndCode={initialTransportation?.end_code || null}
						on:transportationUpdate={handleTransportationUpdate}
						on:clear={handleLocationClear}
					/>
				</div>
			</div>

			<!-- Basic Information Section -->
			<div class="card bg-base-100 border border-base-300 shadow-lg">
				<div class="card-body p-6">
					<div class="flex items-center gap-3 mb-6">
						<div class="p-2 bg-primary/10 rounded-lg">
							<InfoIcon class="w-5 h-5 text-primary" />
						</div>
						<h2 class="text-xl font-bold">{$t('adventures.basic_information')}</h2>
					</div>

					<div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
						<!-- Left Column -->
						<div class="space-y-4">
							<!-- Name Field -->
							<div class="flex flex-col">
								<label class="field-label" for="name"
									>{$t('adventures.name')} <span class="text-error">*</span></label
								>
								<input
									type="text"
									id="name"
									bind:value={transportation.name}
									class="input bg-base-100/80 focus:bg-base-100"
									placeholder={$t('transportation.enter_transportation_name')}
									required
								/>
							</div>

							<!-- Type Field -->
							<div class="flex flex-col">
								<label class="field-label" for="type">
									{$t('transportation.type')} <span class="text-error">*</span>
								</label>
								<select
									class="select w-full bg-base-100 text-base-content"
									name="type"
									id="type"
									required
									bind:value={transportation.type}
								>
									<option disabled value="">{$t('transportation.select_type')}</option>
									{#each Object.entries(TRANSPORTATION_TYPES_ICONS) as [key, icon]}
										<option value={key}>{icon} {key.charAt(0).toUpperCase() + key.slice(1)}</option>
									{/each}
								</select>
							</div>

							<!-- Flight Number Field -->
							<div class="flex flex-col">
								<label class="field-label" for="flight_number"
									>{$t('transportation.flight_number')}</label
								>
								<input
									type="text"
									id="flight_number"
									bind:value={transportation.flight_number}
									class="input bg-base-100/80 focus:bg-base-100"
									placeholder={$t('transportation.enter_flight_number')}
								/>
							</div>

							<!-- Start/End Codes -->
							{#if transportation.type === 'plane' || airportMode}
								<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
									<div class="flex flex-col">
										<label class="field-label" for="start_code">
											{$t('transportation.departure_code') || 'Departure code'}
										</label>
										<input
											type="text"
											id="start_code"
											value={startCodeField}
											oninput={handleStartCodeEvent}
											class="input bg-base-100/80 focus:bg-base-100 uppercase"
											maxlength="5"
											placeholder={airportMode ? 'JFK' : $t('transportation.departure_code')}
										/>
									</div>
									<div class="flex flex-col">
										<label class="field-label" for="end_code">
											{$t('transportation.arrival_code') || 'Arrival code'}
										</label>
										<input
											type="text"
											id="end_code"
											value={endCodeField}
											oninput={handleEndCodeEvent}
											class="input bg-base-100/80 focus:bg-base-100 uppercase"
											maxlength="5"
											placeholder={airportMode ? 'LHR' : $t('transportation.arrival_code')}
										/>
									</div>
								</div>
							{/if}

							<!-- Rating Field -->
							<div class="flex flex-col">
								<label class="field-label" for="rating">{$t('adventures.rating')}</label>
								<div
									class="flex items-center gap-4 p-3 bg-base-100/80 border border-base-300 rounded-lg"
								>
									<div class="rating">
										<input
											type="radio"
											name="rating"
											id="rating"
											class="rating-hidden"
											checked={Number.isNaN(transportation.rating)}
										/>
										{#each [1, 2, 3, 4, 5] as star}
											<input
												type="radio"
												name="rating"
												class="mask mask-star-2 bg-warning"
												onclick={() => (transportation.rating = star)}
												checked={transportation.rating === star}
											/>
										{/each}
									</div>
									{#if !Number.isNaN(transportation.rating)}
										<button
											type="button"
											class="btn btn-sm btn-error btn-outline gap-2"
											onclick={() => (transportation.rating = NaN)}
										>
											<ClearIcon class="w-4 h-4" />
											{$t('adventures.remove')}
										</button>
									{/if}
								</div>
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
									bind:value={transportation.link}
									oninput={() => (linkError = '')}
									aria-invalid={linkError ? 'true' : undefined}
									aria-describedby={linkError ? 'link-error' : undefined}
									class="input bg-base-100/80 focus:bg-base-100"
									placeholder={$t('transportation.enter_link')}
								/>
								{#if linkError}
									<p id="link-error" class="mt-1 text-sm text-error" role="alert">{linkError}</p>
								{/if}
							</div>

							<MoneyInput
								label={$t('adventures.price')}
								value={moneyValue}
								defaultCurrency={preferredCurrency}
								on:change={(event) => {
									transportation.price = event.detail.amount;
									transportation.price_currency = event.detail.currency || preferredCurrency;
								}}
							/>

							<!-- Description Field -->
							<div class="flex flex-col">
								<label class="field-label" for="description">{$t('adventures.description')}</label>
								<MarkdownEditor
									id="description"
									bind:text={transportation.description}
									editor_height="h-32"
									enableFetch
									fetchName={transportation.name}
									fetchLang={$locale || 'en'}
									fetchDisabled={!transportation.name || !transportation.type}
								/>
							</div>
						</div>
					</div>
				</div>
			</div>

			<!-- Departure/Arrival Dates & Timezone Section -->
			<div class="card bg-base-100 border border-base-300 shadow-lg">
				<div class="card-body p-6">
					<div class="flex items-center gap-3 mb-6">
						<div class="p-2 bg-info/10 rounded-lg">
							<svg class="w-5 h-5 text-info" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"
								/>
							</svg>
						</div>
						<h2 class="text-xl font-bold">{$t('adventures.dates')}</h2>
					</div>

					<div class="space-y-4">
						<!-- All Day and Constrain Dates Toggles -->
						<div class="flex flex-wrap gap-4">
							<label class="flex items-center gap-2 cursor-pointer">
								<input
									type="checkbox"
									class="toggle toggle-primary"
									checked={allDay}
									onchange={handleAllDayToggle}
								/>
								<span class="font-semibold text-sm text-base-content"
									>{$t('adventures.all_day')}</span
								>
							</label>

							{#if collection}
								<label class="flex items-center gap-2 cursor-pointer">
									<input
										type="checkbox"
										class="toggle toggle-secondary"
										bind:checked={constrainDates}
									/>
									<span class="font-semibold text-sm text-base-content"
										>{$t('adventures.date_constrain')}</span
									>
								</label>
							{/if}
						</div>

						{#if dateError}
							<div class="alert alert-error bg-error/10 border border-error/30 text-error">
								<InfoIcon class="w-4 h-4" />
								<span class="text-sm">{$t(dateError)}</span>
							</div>
						{/if}

						<div class="grid grid-cols-1 items-start lg:grid-cols-2 xl:grid-cols-4 gap-4">
							<!-- Departure Date -->
							<div class="flex flex-col">
								<label class="field-label" for="departure-date"
									>{$t('transportation.departure_date')}</label
								>
								<DateInput
									id="departure-date"
									bind:value={localStartDate}
									onchange={handleStartDateChange}
									showTime={!allDay}
									min={constrainDates ? constraintStartDate : undefined}
									max={constrainDates ? constraintEndDate : undefined}
								/>
							</div>

							<!-- Arrival Date -->
							<div class="flex flex-col">
								<label class="field-label" for="arrival-date"
									>{$t('transportation.arrival_date')}</label
								>
								<DateInput
									id="arrival-date"
									bind:value={localEndDate}
									defaultView={localStartDate}
									onchange={handleLocalDateChange}
									showTime={!allDay}
									min={constrainDates ? constraintStartDate : undefined}
									max={constrainDates ? constraintEndDate : undefined}
								/>
							</div>

							<!-- Timezone Selector (only for timed transportation) -->
							{#if !allDay}
								<TimezoneSelector
									bind:selectedTimezone={selectedStartTimezone}
									label={$t('transportation.departure_timezone') ?? 'Departure timezone'}
								/>
								<TimezoneSelector
									bind:selectedTimezone={selectedEndTimezone}
									label={$t('transportation.arrival_timezone') ?? 'Arrival timezone'}
								/>
							{/if}
						</div>
					</div>
				</div>
			</div>
		</div>
	</div>

	<!-- Action Buttons -->
	<div
		class="shrink-0 border-t border-base-300 bg-base-100/90 backdrop-blur-lg px-4 md:px-6 py-3 md:py-4 flex gap-3 justify-end"
	>
		<button
			class="btn btn-primary gap-2"
			disabled={!transportation.name || !transportation.type || isReverseGeocoding || !!dateError}
			onclick={handleSave}
		>
			{#if isReverseGeocoding}
				<span class="loading loading-spinner loading-sm"></span>
				{$t('adventures.processing')}...
			{:else}
				<SaveIcon class="w-5 h-5" />
				{$t('adventures.continue')}
			{/if}
		</button>
	</div>
</div>

<style>
	select option {
		background-color: var(--color-base-100);
		color: var(--color-base-content);
	}
</style>
