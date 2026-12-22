<script lang="ts">
	import { run } from 'svelte/legacy';

	import type {
		Collection,
		Trail,
		Activity,
		Visit,
		ContentImage,
		TransportationVisit,
		TravelerSummary,
		MoneyValue
	} from '#lib/types.js';
	import { travelerName } from '#lib/travelers.js';
	import { DEFAULT_CURRENCY, formatMoney, toMoneyValue } from '#lib/money.js';
	import MoneyInput from '../shared/MoneyInput.svelte';
	import { visitFormZone } from '#lib/collections/plan.js';
	import TravelerPicker from './TravelerPicker.svelte';
	import VisitTravelers from './VisitTravelers.svelte';
	import VisitPhotos from './VisitPhotos.svelte';
	import { withVisitPhotos } from '#lib/images.js';
	import TimezoneSelector from '../TimezoneSelector.svelte';
	import { defaultTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { t } from 'svelte-i18n';
	import {
		updateLocalDate,
		updateUTCDate,
		validateDateRange,
		toDateOnlyLocal,
		toTimedLocalDefault,
		formatDateInTimezone,
		formatAllDayDate
	} from '#lib/dateUtils.js';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { page } from '$app/state';
	import { onMount, tick } from 'svelte';
	import { isVisitAllDay, allDayDatePart } from '#lib';
	import { createEventDispatcher } from 'svelte';

	// Icons
	import CalendarIcon from '~icons/mdi/calendar';
	import ClockIcon from '~icons/mdi/clock';
	import MapMarkerIcon from '~icons/mdi/map-marker';
	import PlusIcon from '~icons/mdi/plus';
	import EditIcon from '~icons/mdi/pencil';
	import TrashIcon from '~icons/mdi/delete';
	import AlertIcon from '~icons/mdi/alert';
	import CheckIcon from '~icons/mdi/check';
	import ArrowLeftIcon from '~icons/mdi/arrow-left';
	import RunFastIcon from '~icons/mdi/run-fast';
	import InfoIcon from '~icons/mdi/information';
	import UploadIcon from '~icons/mdi/upload';
	import CloseIcon from '~icons/mdi/close';
	import ActivityComposer from '../activities/ActivityComposer.svelte';
	import ActivityCard from '../cards/ActivityCard.svelte';
	import CardRating from '../cards/parts/CardRating.svelte';
	import StarInput from '../shared/StarInput.svelte';
	import DateInput from '../shared/DateInput.svelte';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import CalendarTodayIcon from '~icons/mdi/calendar-today';

	interface Props {
		// Props
		collection?: Collection | null;
		selectedStartTimezone?: string;
		utcStartDate?: string | null;
		utcEndDate?: string | null;
		note?: string | null;
		visits?: Visit[] | null;
		objectId: string;
		trails?: Trail[];
		measurementSystem?: 'metric' | 'imperial';
		/** The uuid of the location's owner; only they may delete a visit for everyone. */
		ownerUuid?: string | null;
		/** The location's gallery, which holds its visits' photos too. */
		images?: ContentImage[];
	}

	let {
		collection = null,
		selectedStartTimezone = $bindable(defaultTimezone(collection)),
		utcStartDate = $bindable(null),
		utcEndDate = $bindable(null),
		note = $bindable(null),
		visits = $bindable(null),
		objectId,
		trails = $bindable([]),
		measurementSystem = 'metric',
		ownerUuid = null,
		images = $bindable([])
	}: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));

	const dispatch = createEventDispatcher();

	// Types

	// Who was there. The signed-in user is on a new visit unless the picker says otherwise.
	const currentUserUuid: string | null = page.data?.user?.uuid ?? null;
	let travelerCandidates: TravelerSummary[] = $state([]);
	let selectedTravelers: string[] = $state(currentUserUuid ? [currentUserUuid] : []);
	// With only the current user to pick, there is nothing to choose.
	let showTravelerPicker = $derived(
		travelerCandidates.some((person) => person.uuid !== currentUserUuid)
	);
	// A visit needs someone on it: saving waits while the picker has nobody checked.
	// (travelersMissing is defined below, after visitIdEditing.)
	// A visit waiting on the delete confirmation because other people were on it.
	let pendingDelete: Visit | null = $state(null);
	let isDeletingVisit = $state(false);

	async function loadTravelerCandidates() {
		try {
			// A visit added from a collection names that collection's people (the server holds it to them).
			const scope = editableCollectionId
				? `?collection=${encodeURIComponent(editableCollectionId)}`
				: '';
			const response = await fetch(`/api/locations/${objectId}/traveler-candidates/${scope}`);
			if (response.ok) travelerCandidates = await response.json();
		} catch (error) {
			console.error('Error loading who can be on a visit:', error);
		}
	}

	function resetTravelers() {
		selectedTravelers = currentUserUuid ? [currentUserUuid] : [];
	}

	function othersOn(visit: Visit): TravelerSummary[] {
		return (visit.travelers ?? []).filter((person) => person.uuid !== currentUserUuid);
	}

	const isLocationOwner = $derived(Boolean(currentUserUuid && ownerUuid === currentUserUuid));
	// The folder or trip this is opened from, when you can edit it: a visit added here belongs to it.
	const editableCollectionId = $derived(
		collection?.audience?.can_edit ? String(collection.id) : null
	);
	// Without a known owner (a new place being created) the person editing is its owner. Editors of
	// the collection this is opened from add visits too.
	const canAdd = $derived(!ownerUuid || isLocationOwner || Boolean(editableCollectionId));
	// Ties the "Today" buttons to the picker's message while it has nobody checked.
	const uid = $props.id();
	const pickerMessageId = `visit-travelers-${uid}`;

	function onVisit(visit: Visit): boolean {
		return (visit.travelers ?? []).some((person) => person.uuid === currentUserUuid);
	}

	/** The server lets the location owner or a traveler remove a visit; anyone else is refused. */
	function canRemove(visit: Visit): boolean {
		return isLocationOwner || onVisit(visit);
	}

	// Component state
	let allDay: boolean = $state(true);
	let localStartDate: string = $state('');
	let localEndDate: string = $state('');
	let fullStartDate: string = $state('');
	let fullEndDate: string = $state('');
	// In a trip with dates, a visit's date pickers start limited to them, for a new visit as for an
	// existing one. The place owner may switch that off to log a visit from before or after the trip;
	// anyone else reaches the place through the trip, so the server holds them to its dates
	// (`visit_outside_trip`) and the switch is not offered.
	const tripHasDates = $derived(Boolean(collection?.start_date && collection?.end_date));
	const datesLocked = $derived(tripHasDates && Boolean(ownerUuid) && ownerUuid !== currentUserUuid);
	let constrainDates: boolean = $state(false);
	$effect.pre(() => {
		constrainDates = tripHasDates;
	});
	const limitDates = $derived(datesLocked || constrainDates);
	/**
	 * The collection a new visit on these days belongs to: the one it is added from, unless the visit
	 * falls outside that trip's dates (the owner logging another time), which is a separate visit.
	 */
	function visitCollectionFor(start: string, end: string): string | null {
		if (!editableCollectionId) return null;
		if (!collection?.start_date || !collection?.end_date) return editableCollectionId;
		const first = start.split('T')[0];
		const last = (end || start).split('T')[0];
		const inTrip =
			first >= collection.start_date.slice(0, 10) && last <= collection.end_date.slice(0, 10);
		return inTrip ? editableCollectionId : null;
	}
	let isEditing = $state(false);
	let visitIdEditing: string | null = $state(null);
	// The visit's rating, 1–5; null when not rated.
	let visitRating: number | null = $state(null);
	// What the visit cost; its currency starts as the user's preferred one.
	const defaultCurrency: string = page.data?.user?.default_currency || DEFAULT_CURRENCY;
	const noCost = (): MoneyValue => ({ amount: null, currency: defaultCurrency });
	let visitCost: MoneyValue = $state(noCost());
	// An existing visit none of whose travelers you can see (they are all on another trip) saves
	// without any, and the server leaves its travelers alone; only a new visit needs one picked.
	const editingUnseenTravelers = $derived(
		Boolean(
			visitIdEditing &&
			(visits?.find((visit) => visit.id === visitIdEditing)?.travelers ?? []).length === 0
		)
	);
	let travelersMissing = $derived(
		showTravelerPicker && selectedTravelers.length === 0 && !editingUnseenTravelers
	);

	// The visit whose activity composer is open, and the saved activity it edits (none when adding).
	let activityComposer: { visitId: string; activity: Activity | null } | null = $state(null);

	function visitCoversDate(visit: Visit, targetDate: string): boolean {
		if (!visit?.start_date) return false;
		const visitStart = visit.start_date.split('T')[0];
		const visitEnd = (visit.end_date || visit.start_date).split('T')[0];
		return targetDate >= visitStart && targetDate <= visitEnd;
	}

	/**
	 * The zone a new visit sends as its own (none when the server should pick it from this device's,
	 * as Mark visited does) and the last day it may record (``visitFormZone``).
	 */
	function zoneFor(isAllDay: boolean) {
		return visitFormZone({
			pickedZone: selectedStartTimezone,
			defaultZone: defaultTimezone(collection),
			allDay: isAllDay,
			tripZone: collection?.type === 'trip' ? collection.timezone : null
		});
	}

	/**
	 * The day "Add today" records: with the zone left on its default, today on this device or in the
	 * trip's zone when that is later (the day Mark visited records); otherwise today in the zone picked.
	 */
	function visitToday(): string {
		return zoneFor(true).lastDay;
	}

	// Someone who reaches the place only through this trip adds visits within its dates, so Add
	// today waits for the trip (the server would refuse it, `visit_outside_trip`).
	let todayOutsideTrip = $derived.by(() => {
		if (!datesLocked || !collection?.start_date || !collection?.end_date) return false;
		const today = visitToday();
		return today < collection.start_date.slice(0, 10) || today > collection.end_date.slice(0, 10);
	});

	// You already went today: someone else's visit today leaves the button for yours.
	let todayCovered = $derived(
		Boolean(visits?.some((visit) => visit.you_went && visitCoversDate(visit, visitToday())))
	);

	let isSavingVisit = $state(false);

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
	// A visit records a day that has happened: today at the latest, as the server counts it for the
	// zone this visit sends (or the one it will pick).
	let formLastDay = $derived(zoneFor(allDay).lastDay);
	let todayMax = $derived(allDay ? formLastDay : `${formLastDay}T23:59`);
	let maxDate = $derived(
		limitDates && constraintEndDate && constraintEndDate < todayMax ? constraintEndDate : todayMax
	);

	// Set the full date range for constraining purposes
	run(() => {
		if (collection && collection.start_date && collection.end_date) {
			fullStartDate = `${collection.start_date}T00:00`;
			fullEndDate = `${collection.end_date}T23:59`;
		}
	});

	// Update local display dates whenever timezone or UTC dates change
	run(() => {
		if (!isEditing) {
			if (allDay) {
				localStartDate = utcStartDate?.substring(0, 10) ?? '';
				localEndDate = utcEndDate?.substring(0, 10) ?? '';
			} else {
				const start = updateLocalDate({
					utcDate: utcStartDate,
					timezone: selectedStartTimezone
				}).localDate;

				const end = updateLocalDate({
					utcDate: utcEndDate,
					timezone: selectedStartTimezone
				}).localDate;

				localStartDate = start;
				localEndDate = end;
			}
		}
	});

	// Helper functions
	function formatDuration(seconds: number): string {
		const hours = Math.floor(seconds / 3600);
		const minutes = Math.floor((seconds % 3600) / 60);
		const secs = seconds % 60;

		if (hours > 0) {
			return `${hours}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
		}
		return `${minutes}:${secs.toString().padStart(2, '0')}`;
	}

	function parseDuration(duration: string): number {
		const parts = duration.split(':').map(Number);
		if (parts.length === 3) {
			return parts[0] * 3600 + parts[1] * 60 + parts[2];
		} else if (parts.length === 2) {
			return parts[0] * 60 + parts[1];
		}
		return 0;
	}

	// Event handlers
	// Entering a start date fills the end with the same day (all-day) or same moment (timed),
	// so logging a single-day visit is one entry. Only fills when the end is empty or now earlier.
	function handleStartDateChange() {
		if (!localStartDate) {
			// An end date without a start is invalid, so clearing the start clears both.
			localEndDate = '';
		} else {
			const startDay = localStartDate.split('T')[0];
			const endDay = localEndDate ? localEndDate.split('T')[0] : '';
			if (!localEndDate || endDay < startDay) {
				localEndDate = allDay ? startDay : toTimedLocalDefault(localStartDate, true);
			}
		}
		handleLocalDateChange();
	}

	function handleLocalDateChange() {
		utcStartDate = updateUTCDate({
			localDate: localStartDate,
			timezone: selectedStartTimezone,
			allDay
		}).utcDate;

		utcEndDate = updateUTCDate({
			localDate: localEndDate,
			timezone: selectedStartTimezone,
			allDay
		}).utcDate;
	}

	function handleAllDayToggle(event: Event) {
		const nextAllDay = (event.currentTarget as HTMLInputElement).checked;

		if (nextAllDay) {
			localStartDate = toDateOnlyLocal(localStartDate);
			localEndDate = toDateOnlyLocal(localEndDate);
		} else {
			localStartDate = toTimedLocalDefault(localStartDate);
			localEndDate = toTimedLocalDefault(localEndDate, true);
		}

		allDay = nextAllDay;

		utcStartDate = updateUTCDate({
			localDate: localStartDate,
			timezone: selectedStartTimezone,
			allDay
		}).utcDate;

		utcEndDate = updateUTCDate({
			localDate: localEndDate,
			timezone: selectedStartTimezone,
			allDay
		}).utcDate;

		if (!allDay) {
			localStartDate = updateLocalDate({
				utcDate: utcStartDate,
				timezone: selectedStartTimezone
			}).localDate;

			localEndDate = updateLocalDate({
				utcDate: utcEndDate,
				timezone: selectedStartTimezone
			}).localDate;
		}
	}

	async function addVisit(): Promise<boolean> {
		// Never send a visit nobody was on.
		if (travelersMissing) return false;
		isSavingVisit = true;
		const visitCollectionId = visitCollectionFor(localStartDate, localEndDate);
		const visitZone = zoneFor(allDay).timezone;
		try {
			// If editing an existing visit, patch instead of creating new
			if (visitIdEditing) {
				const editingId = visitIdEditing;
				const response = await fetch(`/api/visits/${editingId}/`, {
					method: 'PATCH',
					headers: {
						'Content-Type': 'application/json'
					},
					body: JSON.stringify({
						start_date: utcStartDate,
						end_date: utcEndDate,
						notes: note,
						rating: visitRating,
						cost: visitCost.amount,
						cost_currency: visitCost.currency || defaultCurrency,
						timezone: selectedStartTimezone,
						// Only sent when the picker is shown and the visit already lists people.
						...(showTravelerPicker && selectedTravelers.length
							? { traveler_uuids: selectedTravelers }
							: {})
					})
				});

				if (response.ok) {
					const updatedVisit: Visit = await response.json();
					visits = visits
						? visits.map((v) => (v.id === editingId ? updatedVisit : v))
						: [updatedVisit];
					// If editVisit removed it from the list, ensure it's present
					if (!visits.some((v) => v.id === updatedVisit.id)) {
						visits = [...visits, updatedVisit];
					}
					dispatch('visitAdded', updatedVisit);
					addToast('success', $t('adventures.visit_updated'));
					visitIdEditing = null;
				} else {
					const data = await response.json().catch(() => null);
					addToast('error', apiErrorMessage(data, $t('adventures.visit_update_failed')));
					return false;
				}
			} else {
				// post to /api/visits for new visit
				const response = await fetch('/api/visits/', {
					method: 'POST',
					headers: {
						'Content-Type': 'application/json'
					},
					body: JSON.stringify({
						object_id: objectId,
						start_date: utcStartDate,
						end_date: utcEndDate,
						notes: note,
						rating: visitRating,
						cost: visitCost.amount,
						cost_currency: visitCost.currency || defaultCurrency,
						...(visitZone ? { timezone: visitZone } : {}),
						device_timezone: localTimeZone(),
						location: objectId,
						...(visitCollectionId ? { collection: visitCollectionId } : {}),
						// Always say who was there; without a picker that is you.
						...(selectedTravelers.length ? { traveler_uuids: selectedTravelers } : {})
					})
				});

				if (response.ok) {
					const newVisit: Visit = await response.json();
					visits = visits ? [...visits, newVisit] : [newVisit];
					dispatch('visitAdded', newVisit);
					addToast('success', $t('adventures.visit_added'));
				} else {
					const data = await response.json().catch(() => null);
					addToast('error', apiErrorMessage(data, $t('adventures.visit_add_failed')));
					return false;
				}
			}

			note = '';
			visitRating = null;
			visitCost = noCost();
			localStartDate = '';
			localEndDate = '';
			utcStartDate = null;
			utcEndDate = null;
			resetTravelers();
			return true;
		} finally {
			isSavingVisit = false;
		}
	}

	async function addTodayVisit() {
		if (todayCovered || todayOutsideTrip || isSavingVisit || visitIdEditing) return;

		const today = visitToday();
		allDay = true;
		localStartDate = today;
		localEndDate = today;
		note = '';
		visitRating = null;
		visitCost = noCost();

		utcStartDate = updateUTCDate({
			localDate: localStartDate,
			timezone: selectedStartTimezone,
			allDay: true
		}).utcDate;

		utcEndDate = updateUTCDate({
			localDate: localEndDate,
			timezone: selectedStartTimezone,
			allDay: true
		}).utcDate;

		await addVisit();
	}

	/** A saved activity replaces its older version on the visit, or is added to it. */
	function saveActivity(saved: Activity) {
		const visitId = activityComposer?.visitId;
		visits = (visits ?? []).map((visit) => {
			if (visit.id !== visitId) return visit;
			const activities = visit.activities ?? [];
			return {
				...visit,
				activities: activities.some((item) => item.id === saved.id)
					? activities.map((item) => (item.id === saved.id ? saved : item))
					: [...activities, saved]
			};
		});
		activityComposer = null;
	}

	async function deleteActivity(visitId: string, activityId: string) {
		if (!confirm($t('adventures.confirm_delete_activity'))) return;

		try {
			const response = await fetch(`/api/activities/${activityId}/`, {
				method: 'DELETE'
			});

			if (response.ok) {
				// Refetch the location data to get the updated visits with correct IDs

				const locationResponse = await fetch(`/api/locations/${objectId}/`);
				if (locationResponse.ok) {
					const updatedLocation = await locationResponse.json();
					visits = updatedLocation.visits;
				} else {
					console.error('Failed to refetch location data:', await locationResponse.text());
				}
			} else {
				console.error('Failed to delete activity:', await response.text());
			}
		} catch (error) {
			console.error('Error deleting activity:', error);
		}
	}

	function editVisit(visit: Visit) {
		isEditing = true;
		visitIdEditing = visit.id;
		const isAllDayEvent = isVisitAllDay(visit.start_date, visit.end_date);
		allDay = isAllDayEvent;

		if ('start_timezone' in visit && typeof visit.start_timezone === 'string') {
			selectedStartTimezone = visit.start_timezone;
			if ('end_timezone' in visit && typeof visit.end_timezone === 'string') {
				selectedStartTimezone = visit.end_timezone;
			}
		} else if (visit.timezone) {
			selectedStartTimezone = visit.timezone;
		}

		if (isAllDayEvent) {
			localStartDate = visit.start_date.split('T')[0];
			localEndDate = visit.end_date.split('T')[0];
		} else {
			localStartDate = updateLocalDate({
				utcDate: visit.start_date,
				timezone: selectedStartTimezone
			}).localDate;

			localEndDate = updateLocalDate({
				utcDate: visit.end_date,
				timezone:
					'end_timezone' in visit && typeof visit.end_timezone === 'string'
						? visit.end_timezone
						: selectedStartTimezone
			}).localDate;
		}

		selectedTravelers = visit.travelers?.map((person) => person.uuid) ?? [];
		note = visit.notes;
		visitRating = visit.rating ?? null;
		visitCost = toMoneyValue(visit.cost ?? null, visit.cost_currency, defaultCurrency);
		constrainDates = tripHasDates;
		utcStartDate = visit.start_date;
		utcEndDate = visit.end_date;

		setTimeout(() => {
			isEditing = false;
		}, 0);
	}

	function cancelEditVisit() {
		visitIdEditing = null;
		resetTravelers();
		note = '';
		visitRating = null;
		visitCost = noCost();
		localStartDate = '';
		localEndDate = '';
		utcStartDate = null;
		utcEndDate = null;
	}

	/** Delete asks first when other people were on the visit, since it is theirs too. */
	async function requestRemoveVisit(visit: Visit) {
		if (othersOn(visit).length > 0) {
			pendingDelete = visit;
		} else {
			await removeVisit(visit.id);
			await focusVisitsListIfGone(visit.id);
		}
	}

	// The visits heading: where focus goes when the row whose button had it is removed.
	let visitsHeading: HTMLElement | undefined = $state();

	/** Once the row is gone, its delete button with it, move focus to the visits heading, not the page. */
	async function focusVisitsListIfGone(visitId: string) {
		await tick();
		if (!(visits ?? []).some((v) => v.id === visitId)) visitsHeading?.focus();
	}

	async function removeVisit(visitId: string, forEveryone = false) {
		const previousVisits = visits ? [...visits] : [];
		if (visits) {
			visits = visits.filter((v) => v.id !== visitId);
		}

		if (activityComposer?.visitId === visitId) activityComposer = null;

		if (visitIdEditing === visitId) {
			cancelEditVisit();
		}

		// Without for_everyone the server only takes the caller off a visit others were on.
		let response: Response;
		try {
			response = await fetch(`/api/visits/${visitId}/${forEveryone ? '?for_everyone=1' : ''}`, {
				method: 'DELETE'
			});
		} catch {
			visits = previousVisits;
			addToast('error', $t('visits.remove_failed'));
			return;
		}
		if (!response.ok) {
			visits = previousVisits;
			// 403 not_a_traveler, 409 visit_has_travelers: the server says why.
			const body = await response.json().catch(() => null);
			addToast('error', apiErrorMessage(body, $t('visits.remove_failed')));
			return;
		}
		// 200 {"result": "detached"}: you came off it and it stays for the others; 204: it is gone.
		const body = response.status === 204 ? null : await response.json().catch(() => null);
		if (body?.result === 'detached') {
			const without = previousVisits.find((v) => v.id === visitId);
			if (without) {
				const updated = {
					...without,
					travelers: (without.travelers ?? []).filter((person) => person.uuid !== currentUserUuid)
				};
				visits = previousVisits.map((v) => (v.id === visitId ? updated : v));
				dispatch('visitAdded', updated);
			}
			addToast('info', $t('visits.removed_you'));
			return;
		}
		dispatch('visitRemoved', visitId);
	}

	async function confirmRemoveVisit(forEveryone: boolean) {
		const visit = pendingDelete;
		if (!visit) return;
		isDeletingVisit = true;
		try {
			await removeVisit(visit.id, forEveryone);
		} finally {
			isDeletingVisit = false;
			closeDeleteDialog();
		}
		// Closing the confirm hands focus back to the button that opened it, which went with its row.
		await focusVisitsListIfGone(visit.id);
	}

	// The confirm is a real modal on the top layer: focus moves into it, and Escape closes it alone.
	let deleteDialog: HTMLDialogElement | undefined = $state();
	$effect(() => {
		if (pendingDelete && deleteDialog && !deleteDialog.open) deleteDialog.showModal();
	});

	function closeDeleteDialog() {
		if (deleteDialog?.open) deleteDialog.close();
		else pendingDelete = null;
	}

	/** A visit changed by joining or leaving it; null means leaving deleted it. */
	function travelersChanged(visitId: string, updated: Visit | null) {
		visits = updated
			? (visits ?? []).map((v) => (v.id === visitId ? updated : v))
			: (visits ?? []).filter((v) => v.id !== visitId);
		if (!updated) dispatch('visitRemoved', visitId);
		else dispatch('visitAdded', updated);
	}

	function handleBack() {
		dispatch('back');
	}

	function handleClose() {
		dispatch('close');
	}

	// Lifecycle
	onMount(async () => {
		loadTravelerCandidates();
		localStartDate = updateLocalDate({
			utcDate: utcStartDate,
			timezone: selectedStartTimezone
		}).localDate;

		localEndDate = updateLocalDate({
			utcDate: utcEndDate,
			timezone: selectedStartTimezone
		}).localDate;

		if (!selectedStartTimezone) {
			selectedStartTimezone = defaultTimezone(collection);
		}
		if (!selectedStartTimezone) {
			selectedStartTimezone = defaultTimezone(collection);
		}
	});

	const dateRange = $derived(validateDateRange(utcStartDate ?? '', utcEndDate ?? ''));
	let isDateValid = $derived(dateRange.valid);
</script>

<div
	class="h-full min-h-0 flex flex-col bg-gradient-to-br from-base-200/30 via-base-100 to-primary/5"
>
	<div class="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 py-4 md:py-5">
		<div class="max-w-full mx-auto space-y-6">
			{#snippet visitEditor()}
				<div class="space-y-4">
					<div class="flex flex-wrap gap-4">
						<label class="flex items-center gap-2 cursor-pointer" for="all-day-toggle">
							<input
								id="all-day-toggle"
								type="checkbox"
								class="toggle toggle-primary"
								checked={allDay}
								onchange={handleAllDayToggle}
							/>
							<span class="font-semibold text-sm text-base-content">{$t('adventures.all_day')}</span
							>
						</label>

						{#if datesLocked}
							<span class="text-sm text-base-content/70" data-testid="visit-dates-locked">
								{$t('adventures.date_constrain_locked')}
							</span>
						{:else if tripHasDates}
							<label class="flex items-center gap-2 cursor-pointer" for="constrain-dates">
								<input
									id="constrain-dates"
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

					{#if !isDateValid}
						<div class="alert alert-error bg-error/10 border border-error/30 text-error">
							<AlertIcon class="w-4 h-4" />
							<span class="text-sm">{$t(dateRange.error ?? 'adventures.invalid_date_range')}</span>
						</div>
					{/if}

					<div class="grid grid-cols-1 items-start lg:grid-cols-3 gap-4">
						<div class="flex flex-col">
							<label class="field-label" for="start-date-input">{$t('adventures.start_date')}</label
							>
							<DateInput
								id="start-date-input"
								bind:value={localStartDate}
								onchange={handleStartDateChange}
								showTime={!allDay}
								min={limitDates ? constraintStartDate : undefined}
								max={maxDate}
							/>
						</div>

						{#if localStartDate}
							<div class="flex flex-col">
								<label class="field-label" for="end-date-input">{$t('adventures.end_date')}</label>
								<DateInput
									id="end-date-input"
									bind:value={localEndDate}
									defaultView={localStartDate}
									onchange={handleLocalDateChange}
									showTime={!allDay}
									min={limitDates ? localStartDate : undefined}
									max={maxDate}
								/>
							</div>
						{/if}

						{#if !allDay}
							<TimezoneSelector bind:selectedTimezone={selectedStartTimezone} />
						{/if}
					</div>

					{#if showTravelerPicker}
						<TravelerPicker
							candidates={travelerCandidates}
							bind:selected={selectedTravelers}
							{currentUserUuid}
							messageId={pickerMessageId}
							allowEmpty={editingUnseenTravelers}
						/>
					{/if}

					<div>
						<label class="field-label" for="visit-notes">{$t('adventures.notes')}</label>
						<textarea
							id="visit-notes"
							class="textarea textarea-bordered w-full mt-1 bg-base-100/80 focus:bg-base-100"
							rows="3"
							placeholder={$t('adventures.notes_placeholder') + '...'}
							bind:value={note}
						></textarea>
					</div>

					<div>
						<span class="field-label">{$t('visits.visit_rating')}</span>
						<div class="mt-1">
							<StarInput
								value={visitRating}
								onchange={(value) => (visitRating = value)}
								label={$t('visits.visit_rating')}
							/>
						</div>
					</div>

					<MoneyInput
						label={$t('visits.visit_cost')}
						value={visitCost}
						{defaultCurrency}
						on:change={(event) => (visitCost = event.detail)}
					/>

					<div class="flex flex-wrap justify-end gap-2">
						{#if visitIdEditing}
							<button
								class="btn btn-ghost btn-sm"
								type="button"
								onclick={cancelEditVisit}
								disabled={isSavingVisit}
							>
								{$t('about.close')}
							</button>
						{/if}
						<button
							class="btn btn-primary btn-sm gap-2"
							type="button"
							disabled={!localStartDate || !isDateValid || isSavingVisit || travelersMissing}
							onclick={() => addVisit()}
						>
							{#if isSavingVisit}
								<span class="loading loading-spinner loading-xs"></span>
							{:else if visitIdEditing}
								<CheckIcon class="w-4 h-4" />
							{:else}
								<PlusIcon class="w-4 h-4" />
							{/if}
							{visitIdEditing ? $t('adventures.update_visit') : $t('adventures.add_visit')}
						</button>
					</div>
				</div>
			{/snippet}

			{#snippet visitActivityActions(visit: Visit)}
				<button
					class="btn btn-outline btn-success btn-xs gap-1"
					title={$t('adventures.add_activity')}
					onclick={() => (activityComposer = { visitId: visit.id, activity: null })}
				>
					<UploadIcon class="w-3 h-3" />
					{$t('adventures.add_activity')}
				</button>
			{/snippet}

			<!-- Add Visit Section: the location's owner, and editors of the collection it is opened from. -->
			{#if !visitIdEditing && canAdd}
				<div class="card bg-base-100 border border-base-300 shadow-lg">
					<div class="card-body p-6">
						<div class="flex flex-wrap items-center justify-between gap-3 mb-6">
							<div class="flex items-center gap-3">
								<div class="p-2 bg-primary/10 rounded-lg">
									<CalendarIcon class="w-5 h-5 text-primary" />
								</div>
								<h2 class="text-xl font-bold">
									{$t('adventures.add_visit')}
								</h2>
							</div>
							<button
								type="button"
								class="btn btn-primary btn-sm gap-2"
								disabled={todayCovered || todayOutsideTrip || isSavingVisit || travelersMissing}
								title={todayCovered
									? $t('adventures.visited_today')
									: todayOutsideTrip
										? $t('adventures.date_constrain_locked')
										: travelersMissing
											? $t('visits.pick_one_traveler')
											: $t('adventures.add_today_visit')}
								aria-describedby={travelersMissing ? pickerMessageId : undefined}
								onclick={() => addTodayVisit()}
							>
								{#if isSavingVisit && localStartDate === visitToday()}
									<span class="loading loading-spinner loading-xs"></span>
								{:else}
									<CalendarTodayIcon class="w-4 h-4" />
								{/if}
								{$t('adventures.add_today_visit')}
							</button>
						</div>

						{@render visitEditor()}
					</div>
				</div>
			{/if}

			<!-- Visits List -->
			<div class="card bg-base-100 border border-base-300 shadow-lg">
				<div class="card-body p-6">
					<div class="flex items-center gap-3 mb-6">
						<div class="p-2 bg-info/10 rounded-lg">
							<MapMarkerIcon class="w-5 h-5 text-info" />
						</div>
						<h2 class="text-xl font-bold" tabindex="-1" bind:this={visitsHeading}>
							{$t('adventures.visits')}
							<span class="text-base font-normal text-base-content/60">({visits?.length || 0})</span
							>
						</h2>
					</div>
					{#if !canAdd && collection?.type === 'trip'}
						<p class="-mt-4 mb-4 text-sm text-base-content/60" data-testid="visits-from-plan">
							{$t('visits.marked_from_plan')}
						</p>
					{/if}

					{#if !visits || visits.length === 0}
						<div class="text-center py-10 text-base-content/60">
							<CalendarIcon class="w-10 h-10 mx-auto mb-3 opacity-40" />
							<p class="text-sm font-medium">{$t('adventures.no_visits')}</p>
							<p class="text-xs text-base-content/40 mt-1 mb-4">
								{$t('adventures.no_visits_description')}
							</p>
							{#if canAdd}
								<button
									type="button"
									class="btn btn-primary btn-sm gap-2"
									disabled={todayCovered || todayOutsideTrip || isSavingVisit || travelersMissing}
									title={todayOutsideTrip
										? $t('adventures.date_constrain_locked')
										: travelersMissing
											? $t('visits.pick_one_traveler')
											: undefined}
									aria-describedby={travelersMissing ? pickerMessageId : undefined}
									onclick={() => addTodayVisit()}
								>
									<CalendarTodayIcon class="w-4 h-4" />
									{$t('adventures.add_today_visit')}
								</button>
							{/if}
						</div>
					{:else}
						<div class="space-y-3">
							{#each visits as visit (visit.id)}
								<div
									class="bg-base-200/50 p-4 rounded-xl border border-base-300 hover:border-primary/30 transition-colors"
									class:ring-2={visitIdEditing === visit.id}
									class:ring-primary={visitIdEditing === visit.id}
								>
									{#if visitIdEditing === visit.id}
										{@render visitEditor()}
										<div class="flex flex-wrap justify-end gap-1 mt-3">
											{@render visitActivityActions(visit)}
										</div>
									{:else}
										<div class="flex items-start justify-between gap-3">
											<div class="flex-1 min-w-0">
												<div class="flex flex-wrap items-center gap-2 mb-1">
													{#if isVisitAllDay(visit.start_date, visit.end_date)}
														<span class="badge badge-outline badge-sm"
															>{$t('adventures.all_day')}</span
														>
													{:else}
														<span class="badge badge-outline badge-sm gap-1">
															<ClockIcon class="w-3 h-3" />
															{$t('adventures.timed')}
														</span>
													{/if}
													{#if visit.timezone && !isVisitAllDay(visit.start_date, visit.end_date)}
														<span class="badge badge-ghost badge-sm">{visit.timezone}</span>
													{/if}
													<!-- The trip it was marked visited from, unless that is the one open here. -->
													{#if visit.collection && visit.collection_name && String(visit.collection) !== String(collection?.id ?? '')}
														<a
															href={`/collections/${visit.collection}`}
															class="badge badge-primary badge-soft badge-sm hover:underline"
															data-testid="visit-from-trip"
														>
															{$t('visits.from_trip', { values: { trip: visit.collection_name } })}
														</a>
													{/if}
												</div>
												<div class="text-base font-semibold truncate">
													{#if isVisitAllDay(visit.start_date, visit.end_date)}
														{formatAllDayDate(visit.start_date, dateFormat)}
														– {formatAllDayDate(visit.end_date, dateFormat)}
													{:else if visit.timezone}
														{formatDateInTimezone(visit.start_date, visit.timezone, dateFormat)}
														– {formatDateInTimezone(visit.end_date, visit.timezone, dateFormat)}
													{:else}
														{formatDateInTimezone(visit.start_date, null, dateFormat)}
														– {formatDateInTimezone(visit.end_date, null, dateFormat)}
													{/if}
												</div>

												{#if visit.rating || visit.cost != null}
													<div class="flex flex-wrap items-center gap-2">
														{#if visit.rating}
															<CardRating rating={visit.rating} />
														{/if}
														{#if visit.cost != null}
															<span
																class="badge badge-ghost badge-sm"
																title={$t('visits.visit_cost')}
															>
																{formatMoney(toMoneyValue(visit.cost, visit.cost_currency))}
															</span>
														{/if}
													</div>
												{/if}

												{#if visit.notes}
													<p
														class="text-sm text-base-content/70 bg-base-100/80 p-2 rounded-lg mt-2 border border-base-300"
													>
														{visit.notes}
													</p>
												{/if}

												<!-- The editor is open to whoever can edit the place, so its visits. -->
												<VisitPhotos
													{visit}
													canAdd
													onchange={(photos) => {
														visits = (visits ?? []).map((v) =>
															v.id === visit.id ? { ...v, images: photos } : v
														);
														images = withVisitPhotos(images, visit, photos);
													}}
												/>

												<VisitTravelers
													{visit}
													{currentUserUuid}
													onchange={(updated) => travelersChanged(visit.id, updated)}
												/>

												{#if visit.activities && visit.activities.length > 0}
													<div class="flex items-center gap-2 mt-2">
														<RunFastIcon class="w-3.5 h-3.5 text-success" />
														<span class="text-xs text-success font-medium">
															{visit.activities.length}
															{$t('adventures.saved_activities')}
														</span>
													</div>
												{/if}
											</div>

											<div class="flex flex-col items-end gap-2 shrink-0">
												<div class="flex gap-1">
													<button
														class="btn btn-ghost btn-sm btn-square"
														title={$t('adventures.edit_visit')}
														onclick={() => editVisit(visit)}
													>
														<EditIcon class="w-4 h-4" />
													</button>
													{#if canRemove(visit)}
														<button
															class="btn btn-ghost btn-sm btn-square text-error"
															title={$t('adventures.remove_visit')}
															onclick={() => requestRemoveVisit(visit)}
														>
															<TrashIcon class="w-4 h-4" />
														</button>
													{/if}
												</div>
												<div class="flex flex-wrap justify-end gap-1">
													{@render visitActivityActions(visit)}
												</div>
											</div>
										</div>
									{/if}

									{#if activityComposer?.visitId === visit.id}
										<div class="mt-4 border-t border-base-300 pt-4">
											{#key activityComposer.activity?.id}
												<ActivityComposer
													visitId={visit.id}
													activity={activityComposer.activity}
													dateStart={visit.start_date}
													dateEnd={visit.end_date}
													timezone={visit.timezone}
													{trails}
													{measurementSystem}
													importedIds={(visit.activities ?? []).flatMap((item) =>
														item.external_service_id ? [item.external_service_id] : []
													)}
													onSaved={saveActivity}
													onCancel={() => (activityComposer = null)}
												/>
											{/key}
										</div>
									{/if}

									<!-- Saved Activities Section -->
									{#if visit.activities && visit.activities.length > 0}
										<div class="mt-4 pt-4 border-t border-base-300">
											<div class="flex items-center gap-2 mb-3">
												<RunFastIcon class="w-4 h-4 text-success" />
												<h4 class="font-medium text-sm">
													{$t('adventures.saved_activities')} ({visit.activities.length})
												</h4>
											</div>

											<div class="space-y-2">
												{#each visit.activities as activity (activity.id)}
													<ActivityCard
														{activity}
														{trails}
														{measurementSystem}
														onEdit={() => (activityComposer = { visitId: visit.id, activity })}
														onDelete={() => deleteActivity(visit.id, activity.id)}
													/>
												{/each}
											</div>
										</div>
									{/if}
								</div>
							{/each}
						</div>
					{/if}
				</div>
			</div>

			{#if (localStartDate || localEndDate) && !visitIdEditing}
				<div class="alert alert-neutral shadow-sm">
					<InfoIcon class="w-5 h-5" />
					<div>
						<div class="font-medium text-sm">{$t('adventures.dates_not_saved')}</div>
						<div class="text-xs opacity-75">{$t('adventures.dates_not_saved_description')}</div>
					</div>
				</div>
			{/if}
		</div>
	</div>

	{#if pendingDelete}
		{@const others = othersOn(pendingDelete)}
		{@const names = others.map(travelerName).join(', ')}
		{@const isOwner = isLocationOwner}
		{@const mine = onVisit(pendingDelete)}
		<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
		<dialog
			bind:this={deleteDialog}
			class="modal"
			aria-labelledby="delete-visit-title"
			onkeydown={(event) => {
				// The editor around this closes on Escape too; this one is only the confirm's.
				if (event.key === 'Escape') event.stopPropagation();
			}}
			oncancel={(event) => {
				if (isDeletingVisit) event.preventDefault();
			}}
			onclose={() => (pendingDelete = null)}
		>
			<div class="modal-box max-w-md">
				<h3 id="delete-visit-title" class="text-lg font-bold">{$t('visits.delete_visit_title')}</h3>
				<p class="py-3 text-sm text-base-content/70">
					{mine
						? $t('visits.stays_for_others', { values: { names } })
						: $t('visits.not_on_visit_owner', { values: { names } })}
				</p>
				<div class="modal-action flex-wrap">
					<button
						type="button"
						class="btn btn-ghost"
						disabled={isDeletingVisit}
						onclick={closeDeleteDialog}
					>
						{$t('adventures.cancel')}
					</button>
					{#if isOwner}
						<div class="flex flex-col items-end gap-1">
							<button
								type="button"
								class="btn btn-error btn-outline"
								disabled={isDeletingVisit}
								onclick={() => confirmRemoveVisit(true)}
							>
								{$t('visits.delete_for_everyone')}
							</button>
							<span class="text-xs text-base-content/60">
								{$t('visits.others_lose_it', { values: { names } })}
							</span>
						</div>
					{/if}
					{#if mine}
						<button
							type="button"
							class="btn btn-primary"
							disabled={isDeletingVisit}
							onclick={() => confirmRemoveVisit(false)}
						>
							{$t('visits.remove_me_from_visit')}
						</button>
					{/if}
				</div>
			</div>
			<button
				type="button"
				class="modal-backdrop"
				aria-label={$t('adventures.cancel')}
				disabled={isDeletingVisit}
				onclick={closeDeleteDialog}
			></button>
		</dialog>
	{/if}

	<div
		class="shrink-0 border-t border-base-300 bg-base-100/90 backdrop-blur-lg px-4 md:px-6 py-3 md:py-4 flex gap-3 justify-end"
	>
		<button class="btn btn-ghost gap-2" onclick={handleBack}>
			<ArrowLeftIcon class="w-5 h-5" />
			{$t('adventures.back')}
		</button>

		<button class="btn btn-primary gap-2" onclick={handleClose}>
			<CheckIcon class="w-5 h-5" />
			{$t('adventures.done')}
		</button>
	</div>
</div>
