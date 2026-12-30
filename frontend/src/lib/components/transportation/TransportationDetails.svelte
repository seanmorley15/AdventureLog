<script lang="ts">
	import { createEventDispatcher, onMount, tick, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	// @ts-ignore
	import { DateTime } from 'luxon';
	import { isAllDayEntry, normalizeBasemapType } from '#lib';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		defaultTimezone,
		defaultTransportEnd,
		toDateOnlyLocal,
		toTimedLocalDefault,
		updateLocalDate,
		updateUTCDate,
		validateLocalRange
	} from '#lib/dateUtils.js';
	import { formSnapshot } from '#lib/form-draft.js';
	import { DEFAULT_CURRENCY, normalizeMoneyPayload } from '#lib/money.js';
	import { addToast } from '#lib/toasts.js';
	import { getTransportationTypeIcon } from '#lib/typeIcons.js';
	import { numberLabel, pinOf, routeName, type Route } from '#lib/transportation.js';
	import type { LngLat } from '#lib/map/routeArc.js';
	import type { Collection, Transportation, User } from '#lib/types.js';
	import MapIcon from '~icons/mdi/map-search-outline';
	import CalendarIcon from '~icons/mdi/calendar';
	import NotesIcon from '~icons/mdi/text';
	import MarkdownEditor from '../MarkdownEditor.svelte';
	import TimezoneSelector from '../TimezoneSelector.svelte';
	import BookingFields from '../shared/BookingFields.svelte';
	import DateRangeFields from '../shared/DateRangeFields.svelte';
	import DialogBody from '../shared/DialogBody.svelte';
	import EditorActions from '../shared/EditorActions.svelte';
	import EditorSection from '../shared/EditorSection.svelte';
	import NameField from '../shared/NameField.svelte';
	import RouteFields from './RouteFields.svelte';
	import RouteMap from './RouteMap.svelte';
	import TypePicker from './TypePicker.svelte';

	const dispatch = createEventDispatcher();

	interface Props {
		/** What is edited: without an id it is created on saving. */
		initialTransportation: Transportation;
		/** How, from and to: shared with the step before this one. */
		route: Route;
		currentUser?: User | null;
		collection?: Collection | null;
		/** Being added: the next step follows. Otherwise saving is all there is. */
		isNew: boolean;
		initialVisitDate?: string | null; // Used to pre-fill visit date when adding from itinerary planner
		near?: LngLat[];
	}

	let {
		initialTransportation,
		route = $bindable(),
		currentUser = null,
		collection = null,
		isNew,
		initialVisitDate = null,
		near = []
	}: Props = $props();

	const preferredCurrency = $derived(currentUser?.default_currency || DEFAULT_CURRENCY);
	const saved = untrack(() => initialTransportation);
	const transportation = $state({
		name: saved.name || '',
		description: saved.description || '',
		rating: saved.rating ?? NaN,
		link: saved.link || '',
		number: saved.flight_number || null,
		price: saved.price ? Number(saved.price) : null,
		price_currency: (saved.price && saved.price_currency) || untrack(() => preferredCurrency),
		date: null as string | null,
		end_date: null as string | null
	});

	// A journey is named after its route until it gets a name of its own.
	const suggestedName = $derived(routeName(route));
	let lastSuggestion = '';
	$effect(() => {
		const suggestion = suggestedName;
		untrack(() => {
			if (suggestion && (!transportation.name || transportation.name === lastSuggestion)) {
				transportation.name = suggestion;
			}
			if (suggestion) lastSuggestion = suggestion;
		});
	});

	// Airports have codes. Other ends only show the ones they already had.
	const hadCodes = Boolean(saved.start_code || saved.end_code) && saved.type !== 'plane';
	const showCodes = $derived(route.type === 'plane' || hadCodes);
	// Stays while it is being emptied: only the one it opened with counts as entered.
	const numberKey = $derived(numberLabel(route.type, saved.flight_number));

	// New journeys start in the trip's time zone (#653, #801); editing keeps the journey's own.
	const defaultZone = defaultTimezone(untrack(() => collection));
	let selectedStartTimezone: string = $state(defaultZone);
	let selectedEndTimezone: string = $state(defaultZone);
	let localStartDate: string = $state('');
	let localEndDate: string = $state('');
	let allDay: boolean = $state(true);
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

	let types: TypePicker | null = $state(null);
	let fields: RouteFields | null = $state(null);
	let nameField: NameField | null = $state(null);
	let booking: BookingFields | null = $state(null);
	let showMap = $state(false);
	let isSaving = $state(false);
	// Name and type are marked once saving without them was tried.
	let showMissing = $state(false);

	function handleAllDayToggle(event: Event) {
		const nextAllDay = (event.currentTarget as HTMLInputElement).checked;

		if (nextAllDay) {
			localStartDate = toDateOnlyLocal(localStartDate);
			localEndDate = toDateOnlyLocal(localEndDate);
		} else {
			localStartDate = toTimedLocalDefault(localStartDate);
			localEndDate = toTimedLocalDefault(localEndDate, true);
			selectedEndTimezone = selectedEndTimezone || selectedStartTimezone;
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

	const code = (text: string) => text.trim().toUpperCase().slice(0, 5) || null;
	const coordinate = (value: number | undefined) =>
		value === undefined ? null : parseFloat(value.toFixed(6));

	function payload(link: string | null) {
		const departureZone = selectedStartTimezone || defaultZone;
		const [from, to] = [pinOf(route.from), pinOf(route.to)];
		const body = {
			name: transportation.name,
			type: route.type,
			description: transportation.description,
			rating: transportation.rating,
			link,
			flight_number: transportation.number || null,
			date: transportation.date,
			end_date: transportation.end_date,
			// Only timed journeys have zones.
			start_timezone: allDay ? null : departureZone,
			end_timezone: allDay ? null : selectedEndTimezone || departureZone,
			from_location: route.from.name.trim() || null,
			to_location: route.to.name.trim() || null,
			origin_latitude: coordinate(from?.lat),
			origin_longitude: coordinate(from?.lng),
			destination_latitude: coordinate(to?.lat),
			destination_longitude: coordinate(to?.lng),
			start_code: showCodes ? code(route.from.code) : null,
			end_code: showCodes ? code(route.to.code) : null,
			// Left out when it is not known here, so that the server keeps it.
			...(collection?.id ? { collection: collection.id } : {}),
			price: transportation.price,
			price_currency: transportation.price_currency
		};
		return transportation.price === null
			? { ...body, price_currency: null }
			: normalizeMoneyPayload(body, 'price', 'price_currency', preferredCurrency);
	}

	export async function save() {
		// Prevent double-clicks while saving
		if (isSaving) return;
		if (!route.type || !transportation.name) {
			showMissing = true;
			(route.type ? nameField : types)?.focus();
			return;
		}
		if (!syncAndValidateDates(true)) {
			document.getElementById('arrival-date')?.focus();
			return;
		}
		const link = booking?.checkedLink();
		if (link === undefined) return;

		isSaving = true;
		try {
			const id = initialTransportation.id;
			const res = await fetch(`/api/transportations${id ? `/${id}` : ''}`, {
				method: id ? 'PATCH' : 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload(link))
			});
			// A refused save keeps the form as it is and stays on this step.
			if (!res.ok) {
				const errorData = await res.json().catch(() => null);
				addToast('error', apiErrorMessage(errorData, $t('transportation.save_failed')));
				return;
			}
			const result = await res.json();
			savedFields = formSnapshot(draftFields());
			dispatch('save', result);
		} catch {
			addToast('error', $t('transportation.save_failed'));
		} finally {
			isSaving = false;
		}
	}

	// What the form held when it opened, or when it was last saved.
	let savedFields: string | null = null;

	function draftFields() {
		return {
			name: transportation.name,
			type: route.type,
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
			number: transportation.number,
			from: route.from.name,
			to: route.to.name,
			fromPin: pinOf(route.from),
			toPin: pinOf(route.to),
			startCode: route.from.code,
			endCode: route.to.code
		};
	}

	export function isDirty(): boolean {
		return savedFields !== null && formSnapshot(draftFields()) !== savedFields;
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

		// Once the name has been filled in from the route: that is not an edit.
		void tick().then(() => (savedFields = formSnapshot(draftFields())));
	});
</script>

<DialogBody>
	<div class="space-y-4">
		<EditorSection title={$t('transportation.route')} icon={getTransportationTypeIcon(route.type)}>
			<TypePicker bind:this={types} bind:value={route.type} {showMissing} />
			<RouteFields bind:this={fields} bind:route {near} />
			{#if showCodes}
				<div class="grid gap-4 sm:grid-cols-2">
					<div>
						<label class="field-label" for="start_code">{$t('transportation.departure_code')}</label
						>
						<input
							type="text"
							id="start_code"
							bind:value={route.from.code}
							class="input w-full uppercase placeholder:normal-case"
							maxlength="5"
						/>
					</div>
					<div>
						<label class="field-label" for="end_code">{$t('transportation.arrival_code')}</label>
						<input
							type="text"
							id="end_code"
							bind:value={route.to.code}
							class="input w-full uppercase placeholder:normal-case"
							maxlength="5"
						/>
					</div>
				</div>
			{/if}
			<button
				type="button"
				class="btn btn-outline max-sm:w-full"
				aria-expanded={showMap}
				onclick={() => (showMap = !showMap)}
			>
				<MapIcon class="h-5 w-5" />
				{showMap ? $t('lodging.hide_map') : $t('transportation.show_map')}
			</button>
			{#if showMap}
				<RouteMap
					{route}
					{near}
					basemapType={normalizeBasemapType(currentUser?.map_style)}
					mapClass="h-80 w-full rounded-field"
					ontap={(lat, lng) => fields?.drop(lat, lng)}
				/>
			{/if}
		</EditorSection>

		<div class="grid items-start gap-4 lg:grid-cols-2">
			<EditorSection title={$t('transportation.journey')} icon={CalendarIcon}>
				<NameField
					bind:this={nameField}
					bind:value={transportation.name}
					placeholder={$t('transportation.enter_transportation_name')}
					{showMissing}
				/>
				<DateRangeFields
					bind:start={localStartDate}
					bind:end={localEndDate}
					startField={{
						id: 'departure-date',
						label: $t('transportation.departure_date'),
						onchange: handleStartDateChange
					}}
					endField={{
						id: 'arrival-date',
						label: $t('transportation.arrival_date'),
						onchange: handleLocalDateChange
					}}
					{allDay}
					onAllDay={handleAllDayToggle}
					error={dateError}
					{collection}
				>
					<TimezoneSelector
						bind:selectedTimezone={selectedStartTimezone}
						label={$t('transportation.departure_timezone')}
					/>
					<TimezoneSelector
						bind:selectedTimezone={selectedEndTimezone}
						label={$t('transportation.arrival_timezone')}
					/>
				</DateRangeFields>
			</EditorSection>

			<BookingFields
				bind:this={booking}
				bind:number={transportation.number}
				numberLabel={numberKey && $t(numberKey)}
				bind:price={transportation.price}
				bind:currency={transportation.price_currency}
				{preferredCurrency}
				bind:link={transportation.link}
				bind:rating={transportation.rating}
			/>
		</div>

		<EditorSection title={$t('adventures.description')} icon={NotesIcon}>
			<MarkdownEditor
				id="description"
				label={$t('adventures.description')}
				bind:text={transportation.description}
				editor_height="h-32"
				enableFetch
				fetchName={transportation.name}
				fetchLang={$locale || 'en'}
				fetchDisabled={!transportation.name || !route.type}
			/>
		</EditorSection>
	</div>

	{#snippet footer()}
		<EditorActions
			{isNew}
			canGoBack={isNew && !initialTransportation.id}
			saving={isSaving}
			onBack={() => dispatch('back')}
			onSave={save}
		/>
	{/snippet}
</DialogBody>
