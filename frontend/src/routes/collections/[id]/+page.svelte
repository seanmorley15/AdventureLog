<script lang="ts">
	import { canOpenProfile } from '#lib/profiles.js';
	import { run } from 'svelte/legacy';

	import type {
		CollectionInvite,
		Collection,
		ContentImage,
		Location,
		Collaborator,
		SlimCollection
	} from '#lib/types.js';
	import type { PageData } from './$types';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { browser } from '$app/env';
	import {
		locationPages,
		locationsLeftOut,
		mergeLocations,
		readCollection
	} from '#lib/collections/load.js';
	import DetailNotFound from '#lib/components/detail/DetailNotFound.svelte';
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import Calendar from '~icons/mdi/calendar';
	import { dateFormatFromUser, formatDateRange } from '#lib/dateFormat.js';
	import ImageDisplayModal from '#lib/components/ImageDisplayModal.svelte';
	import { normalizeContentImage } from '#lib/images.js';
	import CollectionAllItems from '#lib/components/collections/CollectionAllItems.svelte';
	import TripWorkspace from '#lib/components/collections/TripWorkspace.svelte';
	import LinkVariant from '~icons/mdi/link-variant';
	import MapMarkerOutline from '~icons/mdi/map-marker-outline';
	import BedOutline from '~icons/mdi/bed-outline';
	import CarOutline from '~icons/mdi/car-outline';
	import NoteTextOutline from '~icons/mdi/note-text-outline';
	import CheckboxMarkedOutline from '~icons/mdi/checkbox-marked-outline';
	import LinkItemsModal from '#lib/components/collections/LinkItemsModal.svelte';
	import type { LinkScope } from '#lib/components/collections/LinkItemsModal.svelte';
	import {
		defaultPlanDay,
		keepTripVisit,
		placementType,
		showsDayPlanner,
		indexedDays,
		placementDayFor,
		spanEndFromVisit,
		startsOutsideTrip,
		type PlanObject,
		type PlanObjectType
	} from '#lib/collections/plan.js';
	import CollectionRecommendationView from '#lib/components/collections/CollectionRecommendationView.svelte';
	import CollectionMap from '#lib/components/collections/CollectionMap.svelte';
	import CollectionStats from '#lib/components/collections/CollectionStats.svelte';
	import CollectionCosts from '#lib/components/collections/CollectionCosts.svelte';
	import CollectionCalendar from '#lib/components/collections/CollectionCalendar.svelte';
	import { DEFAULT_CURRENCY } from '#lib/money.js';
	import FolderMultiple from '~icons/mdi/folder-multiple';
	import FormatListBulleted from '~icons/mdi/format-list-bulleted';
	import CollectionAbout from '#lib/components/collections/CollectionAbout.svelte';
	import Menu from '#lib/components/shared/Menu.svelte';
	import type { Tab } from '#lib/components/shared/Tabs.svelte';
	import TabsWithMore from '#lib/components/shared/TabsWithMore.svelte';
	import Lightbulb from '~icons/mdi/lightbulb';
	import Airplane from '~icons/mdi/airplane';
	import Timeline from '~icons/mdi/timeline';
	import MapIcon from '~icons/mdi/map';
	import ChartBar from '~icons/mdi/chart-bar';
	import Plus from '~icons/mdi/plus';
	import FilePdfBox from '~icons/mdi/file-pdf-box';
	import CalendarExport from '~icons/mdi/calendar-export';
	import ContentCopy from '~icons/mdi/content-copy';
	import DownloadIcon from '~icons/mdi/download';
	import {
		collectionActions,
		downloadTripCalendar,
		duplicateCollection,
		exportCollectionZip,
		type CollectionAction
	} from '#lib/collections/actions.js';
	import { copyToClipboard } from '#lib/index.js';
	import ArchiveArrowDown from '~icons/mdi/archive-arrow-down';
	import ArchiveArrowUp from '~icons/mdi/archive-arrow-up';
	import ExitRun from '~icons/mdi/exit-run';
	import DeleteCollectionDialog from '#lib/components/collections/DeleteCollectionDialog.svelte';
	import TrashCan from '~icons/mdi/trash-can-outline';
	import LeaveCollectionDialog from '#lib/components/collections/LeaveCollectionDialog.svelte';
	import TripWrapUpBanner from '#lib/components/collections/TripWrapUpBanner.svelte';
	import MergeCopiesBanner from '#lib/components/collections/MergeCopiesBanner.svelte';
	import ImageOutline from '~icons/mdi/image-outline';
	import CashMultiple from '~icons/mdi/cash-multiple';
	import ImageMultiple from '~icons/mdi/image-multiple';
	import TextBoxOutline from '~icons/mdi/text-box-outline';
	import CheckCircleOutline from '~icons/mdi/check-circle-outline';
	import SocialShareModal from '#lib/components/SocialShareModal.svelte';
	import CollectionPdfDialog from '#lib/components/collections/CollectionPdfDialog.svelte';
	import InviteCard from '#lib/components/collections/InviteCard.svelte';
	import CollectionShareSheet, {
		type ShareSheetTab
	} from '#lib/components/collections/CollectionShareSheet.svelte';
	import { STORY_GROUP_NAMES } from '#lib/collections/story.js';
	import CollectionStory from '#lib/components/collections/story/CollectionStory.svelte';
	import CollectionStoryTab from '#lib/components/collections/story/CollectionStoryTab.svelte';
	import CommentMultipleOutline from '~icons/mdi/comment-multiple-outline';
	import CollectionDiscussion from '#lib/components/collections/discussion/CollectionDiscussion.svelte';
	import ShareVariant from '~icons/mdi/share-variant';
	import PencilIcon from '~icons/mdi/pencil';
	import CollectionModal from '#lib/components/collections/CollectionModal.svelte';
	import EyeOutline from '~icons/mdi/eye-outline';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		linkLocationToCollection,
		toggleArchived as flipArchived
	} from '#lib/collection-membership.js';
	import NoteModal from '#lib/components/NoteModal.svelte';
	import ChecklistModal from '#lib/components/ChecklistModal.svelte';
	import LodgingModal from '#lib/components/lodging/LodgingModal.svelte';
	import TransportationModal from '#lib/components/transportation/TransportationModal.svelte';
	import LocationModal from '#lib/components/locations/LocationModal.svelte';
	import UserAvatar from '#lib/components/UserAvatar.svelte';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(data.user));

	function getCollectionFromPageData(pageData: PageData): Collection | null | undefined {
		return (
			(pageData.props as { collection?: Collection; adventure?: Collection }).collection ??
			(pageData.props as { collection?: Collection; adventure?: Collection }).adventure
		);
	}

	let collection: Collection | undefined = $state();
	let workspace: TripWorkspace | undefined = $state();

	// Back-navigation from a location lands on the same spot in the list.
	export const snapshot = {
		capture: () => workspace?.getScrollTop() ?? 0,
		restore: (top: number) => {
			if (top <= 0) return;
			let frames = 0;
			const apply = () => {
				if (workspace) workspace.setScrollTop(top);
				else if (++frames < 30) requestAnimationFrame(apply);
			};
			apply();
		}
	};
	let notFound: boolean = $state(false);
	let isLocationModalOpen: boolean = $state(false);
	let locationModalInitialStep: 'visits' | null = $state(null);
	let isLodgingModalOpen: boolean = $state(false);
	let isTransportationModalOpen: boolean = $state(false);
	let isChecklistModalOpen: boolean = $state(false);
	let isNoteModalOpen: boolean = $state(false);
	// Edit placeholders used when creating new items from FAB dropdown
	let adventureToEdit: any = $state(null);
	let transportationToEdit: any = $state(null);
	let noteToEdit: any = $state(null);
	let checklistToEdit: any = $state(null);
	let lodgingToEdit: any = $state(null);
	let heroImages: ContentImage[] = $state([]);
	let modalInitialIndex: number = $state(0);
	let isImageModalOpen: boolean = $state(false);
	let linkScope = $state<LinkScope | null>(null);

	// Shared helpers for keeping collection sub-items in sync after modal actions
	type CollectionArrayKey = 'locations' | 'transportations' | 'lodging' | 'notes' | 'checklists';

	function ensureCollectionArray(key: CollectionArrayKey) {
		if (!collection) return [] as any[];
		if (!(collection as any)[key]) {
			(collection as any)[key] = [];
		}
		return (collection as any)[key] as any[];
	}

	function upsertCollectionItem(key: CollectionArrayKey, item: any) {
		if (!item || item.id === undefined || item.id === null || !collection) return;
		const items = ensureCollectionArray(key);
		const existing = items.find((entry: any) => String(entry.id) === String(item.id));
		if (key === 'locations') {
			// The location API sends no ``trip_visit``: keep the trip's, or read the trip again.
			const kept = keepTripVisit(existing, item, collection.type === 'trip');
			item = kept.location;
			if (kept.stale) void refreshCollection();
		}
		(collection as any)[key] = existing
			? items.map((entry: any) => (String(entry.id) === String(item.id) ? item : entry))
			: [...items, item];
		if (key === 'locations' && Array.isArray(item.visits)) {
			// A visit deleted in the editor is cleared from its stop on the server; do the same here.
			const visitIds = new Set(item.visits.map((visit: any) => String(visit.id)));
			collection.itinerary = (collection.itinerary ?? []).map((placement) =>
				String(placement.object_id) === String(item.id) &&
				placement.logged_visit &&
				!visitIds.has(String(placement.logged_visit))
					? { ...placement, logged_visit: null }
					: placement
			);
		}
		collection = { ...collection }; // trigger reactivity so cost summary & UI refresh immediately
	}

	// Helper to upload prefilled images (temp ids starting with 'rec-') sequentially
	async function importPrefilledImagesForItem(
		item: any,
		contentType: string,
		collectionKey: 'locations' | 'lodging'
	) {
		if (!item || !item.images || item.images.length === 0) return;
		const prefilled = item.images.filter((img: any) => img.id && String(img.id).startsWith('rec-'));
		if (prefilled.length === 0) return;

		// If we don't have a server id yet, retry a few times because the modal flow may set it asynchronously.
		let attempts = 0;
		const maxAttempts = 6;
		const attemptDelayMs = 2000;

		while ((!item.id || String(item.id).trim() === '') && attempts < maxAttempts) {
			attempts += 1;
			console.debug(`Waiting for server id for item (attempt ${attempts}/${maxAttempts})`);
			// Try to find an updated item in the collection by matching name and collection membership
			const candidates = (collection as any)[collectionKey] || [];
			const match = candidates.find(
				(c: any) =>
					c.name === item.name &&
					(c.collections || c.collection) &&
					collection &&
					String(c.collections || c.collection || '') === String(collection.id)
			);
			if (match && match.id) {
				item.id = match.id;
				break;
			}
			await new Promise((r) => setTimeout(r, attemptDelayMs));
		}

		if (!item.id || String(item.id).trim() === '') {
			console.warn('Unable to obtain server id for item; skipping image import for', item);
			return;
		}

		for (const img of prefilled) {
			try {
				const res = await fetch(img.image);
				if (!res.ok) throw new Error('Failed to fetch image');
				const blob = await res.blob();
				const file = new File([blob], 'image.jpg', { type: blob.type || 'image/jpeg' });
				const form = new FormData();
				form.append('image', file);
				form.append('object_id', item.id);
				form.append('content_type', contentType || 'location');
				form.append('source', img.source || 'google');

				const upload = await fetch('/locations?/image', {
					method: 'POST',
					body: form,
					credentials: 'same-origin'
				});
				if (!upload.ok) throw new Error('Upload failed');
				const newData = await upload.json();
				const newImage = newData && newData.data ? newData.data : newData;

				// Replace temporary image in the item and in the collection
				item.images = item.images.map((i: any) =>
					String(i.id) === String(img.id)
						? normalizeContentImage({
								...newImage,
								id: newImage.id,
								image: newImage.image,
								is_primary: newImage.is_primary || false
							})
						: i
				);

				// Upsert the updated item back into the collection to refresh UI bindings
				upsertCollectionItem(collectionKey, item);
				addToast('success', $t('adventures.image_upload_success'));
			} catch (err) {
				console.error('Error importing prefilled image for item:', err);
				addToast('error', $t('adventures.image_upload_error'));
			}
		}
	}

	// View state from URL params
	type ViewType =
		| 'all'
		| 'plan'
		| 'read'
		| 'story'
		| 'discussion'
		| 'map'
		| 'calendar'
		| 'recommendations'
		| 'stats'
		| 'budget';
	let currentView = $state<ViewType>('plan');
	// Get default view based on available views
	let defaultView = $state<ViewType>('plan');

	let isPdfDialogOpen = $state(false);
	let isLeaveDialogOpen = $state(false);
	let isDeleteDialogOpen = $state(false);
	let isSocialShareModalOpen = $state(false);

	const preferredCurrency = $derived(
		(data.user as { default_currency?: string } | null)?.default_currency || DEFAULT_CURRENCY
	);

	let isCollectionModalOpen = $state(false);

	// Merge the saved details into the open collection immediately, then quietly refetch so
	// derived data (itinerary days, status, audience) catches up without a page reload.
	async function handleCollectionSaved(event: CustomEvent<SlimCollection>) {
		isCollectionModalOpen = false;
		if (!collection) return;
		const saved = event.detail;
		const id = collection.id;
		collection = {
			...collection,
			name: saved.name,
			description: saved.description,
			is_public: saved.is_public,
			start_date: saved.start_date,
			end_date: saved.end_date,
			type: saved.type,
			timezone: saved.timezone,
			day_count: saved.day_count,
			link: saved.link,
			status: saved.status,
			days_until_start: saved.days_until_start,
			primary_image: saved.primary_image
		} as Collection;
		const fresh = await readCollection(id);
		if (fresh && collection?.id === id) collection = { ...collection, ...fresh };
	}

	// Re-reads the trip after something only the server works out changed: who is on its visits
	// (the sharing sheet), or a location's visits (``trip_visit``).
	async function refreshCollection(): Promise<void> {
		const id = collection?.id;
		if (!id) return;
		const planned = collection?.itinerary;
		const fresh = await readCollection(id);
		if (!fresh || collection?.id !== id) return;
		// Something was put on the plan while this was read, so it may be missing here: read again.
		if (collection.itinerary !== planned) return refreshCollection();
		collection = { ...collection, ...fresh };
	}

	// A long list of locations is not sent with the page: read it a part at a time, showing what is here.
	let locationsLoad = $state<'loading' | 'failed' | null>(null);
	async function loadLocations(id: string) {
		if (locationsLoad === 'loading') return;
		locationsLoad = 'loading';
		const query: Record<string, string> = {};
		const secret = page.url.searchParams.get('s');
		if (secret) query.s = secret;
		if (page.url.searchParams.get('preview') === 'story') query.as = 'story';
		try {
			for await (const rows of locationPages(id, query)) {
				if (collection?.id !== id) break;
				collection = { ...collection, locations: mergeLocations(collection.locations ?? [], rows) };
			}
			locationsLoad = null;
		} catch {
			locationsLoad = 'failed';
		}
		// Another collection was opened meanwhile, and it may be long too.
		if (collection && collection.id !== id) {
			locationsLoad = null;
			if (locationsLeftOut(collection)) void loadLocations(collection.id);
		}
	}

	function resetCollectionPageUiState() {
		isCollectionModalOpen = false;
		isLocationModalOpen = false;
		isLodgingModalOpen = false;
		isTransportationModalOpen = false;
		isChecklistModalOpen = false;
		isNoteModalOpen = false;
		adventureToEdit = null;
		transportationToEdit = null;
		noteToEdit = null;
		checklistToEdit = null;
		lodgingToEdit = null;
		isImageModalOpen = false;
		linkScope = null;
		isSocialShareModalOpen = false;
		isShareSheetOpen = false;
	}

	function applyCollectionPageData(collectionData: Collection | null | undefined) {
		if (!collectionData) {
			notFound = true;
			collection = undefined;
			resetCollectionPageUiState();
			return;
		}

		notFound = false;
		const previous = untrack(() => collection);
		const leftOut = locationsLeftOut(collectionData);
		// The same collection read again keeps the locations it shows until they are read again too.
		collection =
			leftOut && previous?.id === collectionData.id
				? { ...collectionData, locations: previous.locations }
				: collectionData;
		if (leftOut && browser) untrack(() => void loadLocations(collectionData.id));
		resetCollectionPageUiState();
	}

	function closeImageModal() {
		isImageModalOpen = false;
	}

	function openImageModal(imageIndex: number) {
		modalInitialIndex = imageIndex;
		isImageModalOpen = true;
	}

	function collaboratorLabel(person: Collaborator): string {
		const role = person.is_owner ? 'owner' : person.role;
		return role
			? `${collaboratorDisplayName(person)} · ${$t(`share.role_${role}`)}`
			: collaboratorDisplayName(person);
	}

	function collaboratorDisplayName(person: Collaborator | null | undefined): string {
		if (!person) return '';
		const fullName = [person.first_name, person.last_name].filter(Boolean).join(' ').trim();
		return fullName || person.username;
	}

	function switchView(view: ViewType) {
		// Start from the address bar: it carries the catalog's q/sort, which page.url does not.
		const url = new URL(location.href);
		url.searchParams.set('view', view);
		goto(url.toString(), { replace: true, reset: false });
	}

	async function handleOpenEdit(
		event: CustomEvent<{ type: CollectionArrayKey; item: any; initialStep?: 'visits' | null }>
	) {
		const { type, item, initialStep = null } = event.detail;

		switch (type) {
			case 'locations': {
				locationModalInitialStep = initialStep;
				if (initialStep === 'visits' && item?.id) {
					try {
						const res = await fetch(`/api/locations/${item.id}/`);
						adventureToEdit = res.ok ? await res.json() : item;
					} catch {
						adventureToEdit = item;
					}
				} else {
					adventureToEdit = item;
				}
				isLocationModalOpen = true;
				break;
			}
			case 'transportations':
				transportationToEdit = item;
				isTransportationModalOpen = true;
				break;
			case 'lodging':
				lodgingToEdit = item;
				isLodgingModalOpen = true;
				break;
			case 'notes':
				noteToEdit = item;
				isNoteModalOpen = true;
				break;
			case 'checklists':
				checklistToEdit = item;
				isChecklistModalOpen = true;
				break;
			default:
				break;
		}
	}

	async function handleLocationAdded(event: CustomEvent<Location>) {
		// Link the location to this collection
		const location = event.detail;
		if (!collection) return;

		try {
			const response = await fetch(`/api/locations/${location.id}/`, {
				method: 'PATCH',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ collections: [...(location.collections || []), collection.id] })
			});

			if (response.ok) {
				// Keep modal open so user can link more locations.
				// Update local collection state so UI reflects the new link immediately.
				try {
					if (!collection.locations) collection.locations = [];
					// Avoid duplicates
					const exists = collection.locations.some((l) => String(l.id) === String(location.id));
					if (!exists) {
						const kept = keepTripVisit(null, location, collection.type === 'trip');
						collection.locations = [...collection.locations, kept.location];
						if (kept.stale) void refreshCollection();
					}
				} catch (e) {
					// if collection shape is unexpected, ignore and continue
					console.warn('Unable to update local collection.locations', e);
				}

				// Show success message but do NOT close the modal or reload the page
				addToast(
					'success',
					$t('adventures.collection_link_location_success') || 'Location added successfully'
				);
			} else {
				addToast(
					'error',
					$t('adventures.collection_link_location_error') || 'Failed to add location'
				);
			}
		} catch (error) {
			console.error('Error linking location:', error);
			addToast(
				'error',
				$t('adventures.collection_link_location_error') || 'Failed to add location'
			);
		}
	}
	function alreadyPlaced(
		type: PlanObjectType,
		objectId: string,
		dayIndex: number | null,
		isGlobal: boolean
	) {
		return (collection?.itinerary ?? []).some((item) => {
			if (placementType(item) !== type || String(item.object_id) !== String(objectId)) return false;
			if (isGlobal) return Boolean(item.is_global);
			if (dayIndex == null) return !item.day_index && !item.is_global;
			return item.day_index === dayIndex;
		});
	}

	async function linkLocation(locationId: string): Promise<boolean> {
		if (!collection) return false;
		if ((collection.locations ?? []).some((item) => String(item.id) === String(locationId)))
			return true;
		const loaded = await fetch(`/api/locations/${locationId}/`);
		const change = loaded.ok
			? await linkLocationToCollection(locationId, collection.id)
			: { ok: false as const, error: await loaded.json().catch(() => null) };
		if (!change.ok) {
			addToast(
				'error',
				apiErrorMessage(change.error, $t('adventures.collection_link_location_error'))
			);
			return false;
		}
		const location = (await loaded.json()) as Location;
		const kept = keepTripVisit(null, location, collection.type === 'trip');
		collection.locations = [...(collection.locations ?? []), kept.location];
		collection = { ...collection };
		if (kept.stale) void refreshCollection();
		return true;
	}

	/** Put an item on the plan. Never toasts and never throws: false says it was not placed. */
	async function placeItem(
		type: PlanObjectType,
		objectId: string,
		dayIndex: number | null,
		isGlobal: boolean
	): Promise<boolean> {
		if (!collection || !dayPlanner) return false;
		if (alreadyPlaced(type, objectId, dayIndex, isGlobal)) return true;
		const location =
			type === 'location' && dayIndex && !isGlobal
				? collection.locations?.find((item) => String(item.id) === String(objectId))
				: null;
		try {
			const response = await fetch(`/api/collections/${collection.id}/itinerary-items/`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					content_type: type,
					object_id: objectId,
					day_index: isGlobal ? null : dayIndex,
					is_global: isGlobal,
					...(location &&
						dayIndex && {
							span_end_index: spanEndFromVisit(location, dayIndex, indexedDays(collection))
						}),
					is_optional: false
				})
			});
			if (!response.ok) return false;
			const data = await response.json();
			if (data?.id) {
				collection.itinerary = [...(collection.itinerary ?? []), data];
				collection = { ...collection };
			}
			return true;
		} catch {
			return false;
		}
	}

	async function addFromLink(type: PlanObjectType, id: string) {
		const scope = linkScope;
		if (!scope || !collection) return;
		if (type === 'location') {
			const linked = await linkLocation(id);
			if (!linked) return;
		}
		if (scope.kind === 'collection' || !dayPlanner) {
			addToast('success', $t('adventures.collection_link_location_success'));
			return;
		}
		const isGlobal = scope.kind === 'global';
		const dayIndex = scope.kind === 'day' ? scope.index : null;
		if (await placeItem(type, id, dayIndex, isGlobal)) {
			addToast('success', $t('itinerary.placement_saved'));
		} else {
			addToast('error', $t('itinerary.save_failed'));
		}
	}

	// Folder layout follows collection type. Dates no longer decide the view.
	let isFolderView = $derived(collection?.type === 'folder');
	// Gather hero images with collection primary image first when available
	run(() => {
		heroImages = (() => {
			const primary = collection?.primary_image ? [collection.primary_image] : [];
			const locationImages = collection?.locations?.flatMap((loc) => loc.images || []) || [];
			const seen = new Set<string>();

			return [...primary, ...locationImages].filter((img) => {
				if (!img || !img.image) return false;
				const key = String(img.id ?? img.image);
				if (seen.has(key)) return false;
				seen.add(key);
				return true;
			});
		})();
	});
	// A public reader, or the owner previewing the story, sees the read-only story.
	let storyMode = $derived(
		!!collection && (collection.audience?.role === 'public' || !!collection.story_preview)
	);
	let isOwner = $derived(!!collection?.audience?.is_owner && !storyMode);
	// A member (not the owner, not a guest link) can leave from here as from the collections list.
	let canLeave = $derived(
		!!collection?.audience?.is_member &&
			!collection.audience.is_owner &&
			!collection.audience.is_guest &&
			!storyMode
	);
	// The owner or a member (not a guest link): they may have copies from leaving to merge back.
	let canMergeCopies = $derived(
		!!collection?.audience &&
			(collection.audience.is_owner || collection.audience.is_member) &&
			!collection.audience.is_guest &&
			!storyMode
	);
	// Owner or editor. Viewers, guest links and story readers change nothing.
	let canModifyCollection = $derived(
		(() => {
			if (!collection || storyMode) return false;
			if (collection.audience) return collection.audience.can_edit;
			const u = data.user as any;
			if (!u) return false;

			const userUuid = u.uuid || null;
			const username = u.username || null;
			const pk = u.pk !== undefined && u.pk !== null ? String(u.pk) : null;
			const owner = collection.user;

			// Direct matches: UUID (primary), username, or numeric pk (stringified)
			if (userUuid && owner === userUuid) return true;
			if (username && owner === username) return true;
			if (pk && owner === pk) return true;

			// Shared with may contain UUIDs or other identifiers
			if (collection.shared_with && Array.isArray(collection.shared_with)) {
				if (userUuid && collection.shared_with.includes(userUuid)) return true;
				if (username && collection.shared_with.includes(username)) return true;
				if (pk && collection.shared_with.includes(pk)) return true;
			}

			return false;
		})()
	);
	const ownerName = $derived.by(() => {
		const owner = collection?.collaborators?.find((person) => person.is_owner);
		return owner ? collaboratorDisplayName(owner) : '';
	});
	// Select mode and the wrap-up review end in bulk actions that need a signed-in member.
	let canSelectItems = $derived(canModifyCollection);
	// Anyone who can open the collection can export it. A story reader's PDF follows the story groups.
	let canExportCollection = $derived(!!collection?.audience || canModifyCollection);
	// The same actions as the collection's card (``collectionActions``). The owner previewing the
	// story reads it as anyone would. Leave is only listed where the page can offer it.
	let collectionMenu = $derived(
		(collection ? collectionActions(collection, storyMode ? null : data.user) : []).filter(
			(action) => action !== 'leave' || canLeave
		)
	);
	const canDo = (action: CollectionAction) => collectionMenu.includes(action);
	let isDownloadingIcs = $state(false);

	async function downloadCalendar() {
		if (!collection || isDownloadingIcs) return;
		isDownloadingIcs = true;
		try {
			await downloadTripCalendar(collection.id);
			addToast('success', $t('calendar.export_success'));
		} catch {
			addToast('error', $t('calendar.export_error'));
		} finally {
			isDownloadingIcs = false;
		}
	}

	let isDuplicating = $state(false);

	async function duplicateThisCollection() {
		if (!collection || isDuplicating) return;
		isDuplicating = true;
		const copy = await duplicateCollection(collection.id);
		isDuplicating = false;
		if (copy) {
			addToast('success', $t('adventures.collection_duplicate_success'));
			goto(`/collections/${copy.id}`);
		} else {
			addToast('error', $t('adventures.collection_duplicate_error'));
		}
	}

	let isExportingZip = $state(false);

	async function exportZip() {
		if (!collection || isExportingZip) return;
		isExportingZip = true;
		try {
			await exportCollectionZip(collection.id);
		} finally {
			isExportingZip = false;
		}
	}

	async function copyCollectionLink() {
		if (!collection) return;
		try {
			await copyToClipboard(`${location.origin}/collections/${collection.id}`);
			addToast('success', $t('adventures.link_copied'));
		} catch {
			addToast('error', $t('adventures.copy_failed'));
		}
	}
	let visibility = $derived(
		collection?.visibility ?? (collection?.is_public ? 'public' : 'private')
	);
	let isShareSheetOpen = $state(false);
	let shareSheetTab = $state<ShareSheetTab>('people');

	function openShareSheet(tab: ShareSheetTab) {
		shareSheetTab = tab;
		isShareSheetOpen = true;
	}
	// The link a reader shares: this page, keeping an unlisted story's secret.
	let storyShareUrl = $derived.by(() => {
		if (!collection || visibility === 'private') return null;
		const url = new URL(`/collections/${collection.id}`, page.url.origin);
		const secret = page.url.searchParams.get('s');
		if (visibility === 'unlisted') {
			if (!secret) return null;
			url.searchParams.set('s', secret);
		}
		return url.toString();
	});
	// Story groups the owner has not turned on, for the preview bar.
	let hiddenStoryGroups = $derived(
		STORY_GROUP_NAMES.filter((group) => !collection?.story_groups?.[group]).map((group) =>
			$t(`share.group_${group}`)
		)
	);
	// Publishing no longer flips place flags. Places that are public stay on the owner's profile.
	let publicLinkedPlaces = $derived(
		(collection?.locations ?? []).filter(
			(place) => place.is_public && (!place.user || place.user.uuid === collection?.user)
		)
	);
	let makingPlacesPrivate = $state(false);
	async function makeLinkedPlacesPrivate() {
		if (!collection || makingPlacesPrivate) return;
		makingPlacesPrivate = true;
		try {
			const response = await fetch(`/api/collections/${collection.id}/make-locations-private/`, {
				method: 'POST'
			});
			if (!response.ok) throw new Error(`HTTP ${response.status}`);
			const result = (await response.json()) as { updated: number; location_ids: string[] };
			const changed = new Set(result.location_ids);
			collection = {
				...collection,
				locations: (collection.locations ?? []).map((place) =>
					changed.has(String(place.id)) ? { ...place, is_public: false } : place
				)
			};
			addToast('success', $t('share.made_private', { values: { count: result.updated } }));
		} catch (error) {
			console.error('Error making locations private:', error);
			addToast('error', $t('share.make_private_failed'));
		} finally {
			makingPlacesPrivate = false;
		}
	}
	// Define available views based on collection type
	let dayPlanner = $derived(collection ? showsDayPlanner(collection) : false);
	// Plan, read, trip all-items, the map, calendar, and recommendations fill the space under the tab bar.
	let lockedPane = $derived(
		currentView === 'plan' ||
			currentView === 'read' ||
			currentView === 'map' ||
			currentView === 'calendar' ||
			currentView === 'story' ||
			currentView === 'discussion' ||
			currentView === 'recommendations' ||
			currentView === 'all'
	);
	let showComposer = $derived(
		!!collection &&
			canModifyCollection &&
			!collection.is_archived &&
			currentView !== 'read' &&
			currentView !== 'plan' &&
			currentView !== 'calendar' &&
			currentView !== 'story' &&
			currentView !== 'discussion' &&
			currentView !== 'recommendations'
	);
	// The header "Add" menu works in every view, so quick-adding never depends on where you are.
	let canQuickAdd = $derived(
		!!collection && canModifyCollection && !collection.is_archived && currentView !== 'read'
	);

	type CreateType = 'location' | 'transportation' | 'lodging' | 'note' | 'checklist';

	// Mid-trip, the header "+" creates onto today's day; otherwise onto Ideas.
	let createDay = $state<number | null>(null);
	let createDayDate = $derived(
		createDay == null
			? null
			: (collection?.itinerary_days?.find((day) => day.index === createDay)?.date ?? null)
	);

	// The new item is already saved (in Ideas). A trip without a day planner has no days, so it
	// stays in Ideas with nothing to report. Otherwise it goes on today's day, or for lodging and
	// transport on the day of its own dates (Ideas if no trip day matches, which is not an error).
	async function placeNew(type: PlanObjectType, record: PlanObject) {
		const today = createDay;
		createDay = null;
		if (!collection || !dayPlanner) return;
		const day = placementDayFor(collection, type, record, today);
		if (day == null) {
			if (startsOutsideTrip(collection, type, record)) {
				addToast('info', $t('itinerary.added_outside_trip'));
			}
			return;
		}
		// A booking's own dates give its length on the server.
		if (!(await placeItem(type, String(record.id), day, false))) {
			addToast('error', $t('itinerary.added_not_placed', { values: { n: day } }));
		}
	}

	function openCreate(type: CreateType) {
		createDay = dayPlanner && collection ? defaultPlanDay(collection) : null;
		if (type === 'location') {
			adventureToEdit = null;
			isLocationModalOpen = true;
		} else if (type === 'transportation') {
			transportationToEdit = null;
			isTransportationModalOpen = true;
		} else if (type === 'lodging') {
			lodgingToEdit = null;
			isLodgingModalOpen = true;
		} else if (type === 'note') {
			noteToEdit = null;
			isNoteModalOpen = true;
		} else {
			checklistToEdit = null;
			isChecklistModalOpen = true;
		}
	}

	// Review from the wrap-up banner: open the list with the unvisited locations ticked.
	let preselect = $state<{ ids: string[]; nonce: number } | undefined>();
	// Never restarts: a still-mounted list ignores a nonce it has already handled.
	let preselectSeq = 0;
	function reviewUnvisited(ids: string[]) {
		preselect = { ids, nonce: ++preselectSeq };
		if (currentView !== 'all') switchView('all');
	}

	async function toggleArchived() {
		if (!collection) return;
		const { archived, ok } = await flipArchived(collection);
		if (ok) {
			collection.is_archived = archived;
			addToast(
				'info',
				$t(
					archived
						? 'adventures.archived_collection_message'
						: 'adventures.unarchived_collection_message'
				)
			);
		} else {
			addToast('error', $t('collection.archive_failed'));
		}
	}

	let availableViews = $derived({
		all: true,
		plan: dayPlanner && !storyMode,
		read: dayPlanner,
		// Members preview the published story here. Readers get it as the whole page.
		story: !storyMode,
		// Plan comments for members; editors and the owner also get the activity feed.
		discussion: !storyMode && !!collection?.audience?.is_member,
		map:
			!dayPlanner &&
			!isFolderView &&
			(collection?.locations?.some((l) => l.latitude && l.longitude) ||
				collection?.lodging?.some((l) => l.latitude && l.longitude) ||
				collection?.transportations?.some(
					(t) =>
						(t.origin_latitude && t.origin_longitude) ||
						(t.destination_latitude && t.destination_longitude)
				) ||
				false),
		// Only an anchored, unarchived trip has calendar dates to show.
		calendar: !isFolderView && !!collection?.start_date && !collection?.is_archived && !storyMode,
		recommendations: canModifyCollection,
		stats: !storyMode,
		budget: !isFolderView && !storyMode
	});
	// Viewing is the plan without its editing controls, so it is not a tab of its own.
	let activeTab = $derived(currentView === 'read' ? 'plan' : currentView);
	let viewTabs = $derived.by(() => {
		const tabs: Tab[] = [];
		const add = (id: ViewType, label: string, icon: Tab['icon']) => {
			if (availableViews[id]) tabs.push({ id, label, icon });
		};

		add('plan', $t('collection.plan'), Timeline);
		add('map', $t('navbar.map'), MapIcon);
		add('all', $t('collections.all_items'), FormatListBulleted);
		add('story', $t('story.tab'), TextBoxOutline);
		add('discussion', $t('comments.tab'), CommentMultipleOutline);
		add('calendar', $t('navbar.calendar'), Calendar);
		add('recommendations', $t('recomendations.recommendations'), Lightbulb);
		add('stats', $t('collections.statistics'), ChartBar);
		add('budget', $t('collection.costs'), CashMultiple);
		return tabs;
	});

	let coverImage = $derived(heroImages[0] ?? null);
	let dates = $derived(
		collection ? formatDateRange(collection.start_date, collection.end_date, dateFormat) : ''
	);
	let statusLabel = $derived(
		collection?.status === 'upcoming'
			? $t('adventures.upcoming')
			: collection?.status === 'in_progress'
				? $t('adventures.in_progress')
				: collection?.status === 'completed'
					? $t('adventures.completed')
					: null
	);
	// One plain line under the name. A phone leaves out what the page shows further down.
	let facts = $derived.by(() => {
		if (!collection) return [];
		const list: { text: string; wide?: boolean }[] = [];
		if (dates) list.push({ text: dates });
		if (dayPlanner) {
			list.push({ text: $t('cards.day_count', { values: { count: collection.day_count ?? 0 } }) });
			if (!dates) list.push({ text: $t('itinerary.dates_not_set') });
		}
		const count = locationsLoad
			? (collection.location_count ?? 0)
			: (collection.locations?.length ?? 0);
		if (count > 0) {
			const noun = count === 1 ? $t('locations.location') : $t('locations.locations');
			list.push({ text: `${count} ${noun.toLocaleLowerCase()}`, wide: dayPlanner });
		}
		if (collection.is_archived) list.push({ text: $t('adventures.archived') });
		if (canLeave && collection.audience) {
			list.push({ text: $t(`share.role_chip_${collection.audience.role}`) });
		}
		if (!storyMode) list.push({ text: $t(`share.visibility_${visibility}`), wide: true });
		return list;
	});
	run(() => {
		defaultView = (dayPlanner ? (storyMode ? 'read' : 'plan') : 'all') as ViewType;
	});
	// Read view from URL params and validate it's available
	run(() => {
		const requested = page.url.searchParams.get('view');
		const view = (requested === 'itinerary' ? 'plan' : requested) as ViewType;
		if (
			view &&
			[
				'all',
				'plan',
				'read',
				'story',
				'discussion',
				'map',
				'calendar',
				'recommendations',
				'stats',
				'budget'
			].includes(view) &&
			availableViews[view]
		) {
			currentView = view;
		} else {
			currentView = defaultView;
		}
	});
	// Apply the collection only when a load returns new data. Switching tabs navigates
	// (`?view=`), which re-runs this effect with the same load result; re-applying it would
	// throw away everything added or changed on the page since it loaded.
	let appliedPageCollection: Collection | null | undefined = undefined;
	let hasAppliedPageData = false;
	$effect.pre(() => {
		const next = getCollectionFromPageData(data);
		if (hasAppliedPageData && next === appliedPageCollection) return;
		hasAppliedPageData = true;
		appliedPageCollection = next;
		applyCollectionPageData(next);
	});
</script>

{#snippet collaboratorAvatar(person: Collaborator)}
	<div class="h-7 w-7 overflow-hidden rounded-full">
		<UserAvatar
			user={person}
			alt={collaboratorDisplayName(person)}
			className="h-7 w-7 rounded-full"
			textClass="text-xs"
		/>
	</div>
{/snippet}

{#snippet invitation(invite: CollectionInvite)}
	<InviteCard {invite} {dateFormat} onDeclined={() => goto('/collections')} />
{/snippet}

{#if notFound}
	{#if data.invite}
		<div class="mx-auto max-w-2xl px-3 py-8 sm:py-16">
			{@render invitation(data.invite)}
			<p class="mt-3 text-center text-sm text-base-content/70">{$t('invites.opens_after')}</p>
		</div>
	{:else if data.guestLinkFailed}
		<DetailNotFound title={$t('share.link_off')} description={$t('share.link_off_text')} />
	{:else}
		<DetailNotFound title={$t('collections.not_found')} />
	{/if}
{/if}

{#if isImageModalOpen && collection}
	<ImageDisplayModal
		images={heroImages}
		initialIndex={modalInitialIndex}
		name={collection.name}
		on:close={closeImageModal}
	/>
{/if}

{#if isCollectionModalOpen && collection && isOwner}
	<CollectionModal
		collectionToEdit={collection}
		on:close={() => (isCollectionModalOpen = false)}
		on:save={handleCollectionSaved}
	/>
{/if}
{#if isDeleteDialogOpen && collection && isOwner}
	<DeleteCollectionDialog
		collectionId={collection.id}
		meUuid={data.user?.uuid ?? null}
		onclose={() => (isDeleteDialogOpen = false)}
		ondeleted={() => goto('/collections')}
	/>
{/if}
{#if isLeaveDialogOpen && collection && canLeave}
	<LeaveCollectionDialog
		collectionId={collection.id}
		kind={collection.type}
		onclose={() => (isLeaveDialogOpen = false)}
		onleft={() => goto('/collections')}
	/>
{/if}

{#if isShareSheetOpen && collection && isOwner}
	<CollectionShareSheet
		bind:collection
		initialTab={shareSheetTab}
		onTravelersAdded={refreshCollection}
		onClose={() => (isShareSheetOpen = false)}
	/>
{/if}

{#if isSocialShareModalOpen && collection && canExportCollection}
	<SocialShareModal
		type="collection"
		id={collection.id}
		name={collection.name}
		isPublic={!!collection.is_public}
		{visibility}
		secret={collection.share_secret ?? page.url.searchParams.get('s')}
		on:close={() => (isSocialShareModalOpen = false)}
	/>
{/if}

{#if isPdfDialogOpen && collection && canExportCollection}
	<CollectionPdfDialog
		{collection}
		signedIn={!!data.user}
		secret={page.url.searchParams.get('s')}
		measurementSystem={(data.user as { measurement_system?: 'metric' | 'imperial' } | null)
			?.measurement_system}
		onClose={() => (isPdfDialogOpen = false)}
	/>
{/if}

{#if linkScope && collection}
	<LinkItemsModal
		{collection}
		scope={linkScope}
		onAdd={addFromLink}
		onClose={() => (linkScope = null)}
	/>
{/if}

{#if isNoteModalOpen && collection}
	<NoteModal
		on:close={() => {
			noteToEdit = null;
			isNoteModalOpen = false;
		}}
		note={noteToEdit}
		{collection}
		user={data.user}
		on:save={(e) => {
			upsertCollectionItem('notes', e.detail);
			noteToEdit = null;
			isNoteModalOpen = false;
		}}
		on:create={(e) => {
			upsertCollectionItem('notes', e.detail);
			void placeNew('note', e.detail);
			noteToEdit = null;
			isNoteModalOpen = false;
		}}
	/>
{/if}

{#if isLocationModalOpen && collection}
	<LocationModal
		on:close={() => {
			adventureToEdit = null;
			locationModalInitialStep = null;
			isLocationModalOpen = false;
		}}
		user={data.user}
		{collection}
		locationToEdit={adventureToEdit}
		initialPhotoDate={adventureToEdit ? null : createDayDate}
		initialStep={locationModalInitialStep}
		on:save={(e) => {
			upsertCollectionItem('locations', e.detail);
			adventureToEdit = null;
			locationModalInitialStep = null;
			isLocationModalOpen = false;
		}}
		on:create={(e) => {
			upsertCollectionItem('locations', e.detail);
			void placeNew('location', e.detail);
			adventureToEdit = null;
			locationModalInitialStep = null;
			isLocationModalOpen = false;
		}}
	/>
{/if}

{#if isTransportationModalOpen && collection}
	<TransportationModal
		on:close={() => {
			transportationToEdit = null;
			isTransportationModalOpen = false;
		}}
		user={data.user}
		{collection}
		{transportationToEdit}
		initialVisitDate={transportationToEdit ? null : createDayDate}
		on:save={(e) => {
			upsertCollectionItem('transportations', e.detail);
			transportationToEdit = null;
			isTransportationModalOpen = false;
		}}
		on:create={(e) => {
			upsertCollectionItem('transportations', e.detail);
			void placeNew('transportation', e.detail);
			transportationToEdit = null;
			isTransportationModalOpen = false;
		}}
	/>
{/if}

{#if isChecklistModalOpen && collection}
	<ChecklistModal
		on:close={() => {
			checklistToEdit = null;
			isChecklistModalOpen = false;
		}}
		{collection}
		user={data.user}
		checklist={checklistToEdit}
		on:save={(e) => {
			upsertCollectionItem('checklists', e.detail);
			checklistToEdit = null;
			isChecklistModalOpen = false;
		}}
		on:create={(e) => {
			upsertCollectionItem('checklists', e.detail);
			void placeNew('checklist', e.detail);
			checklistToEdit = null;
			isChecklistModalOpen = false;
		}}
	/>
{/if}

{#if isLodgingModalOpen && collection}
	<LodgingModal
		on:close={() => {
			lodgingToEdit = null;
			isLodgingModalOpen = false;
		}}
		{collection}
		user={data.user}
		{lodgingToEdit}
		initialVisitDate={lodgingToEdit ? null : createDayDate}
		on:save={(e) => {
			upsertCollectionItem('lodging', e.detail);
			lodgingToEdit = null;
			isLodgingModalOpen = false;
		}}
		on:create={(e) => {
			upsertCollectionItem('lodging', e.detail);
			void placeNew('lodging', e.detail);
			lodgingToEdit = null;
			isLodgingModalOpen = false;
		}}
	/>
{/if}

{#if !collection && !notFound}
	<div class="hero min-h-screen overflow-x-hidden">
		<div class="hero-content">
			<span class="loading loading-spinner w-24 h-24 text-primary"></span>
		</div>
	</div>
{/if}

{#snippet locationsProgress(collection: Collection)}
	{#if locationsLoad}
		{@const loaded = collection.locations?.length ?? 0}
		{@const total = collection.location_count ?? loaded}
		<div class="mx-3 mt-3 flex shrink-0 items-center gap-3 text-sm sm:mx-4" role="status">
			{#if locationsLoad === 'loading'}
				<span>{$t('collection.loading_locations', { values: { loaded, total } })}</span>
				<progress class="progress min-w-0 flex-1 progress-primary" value={loaded} max={total}
				></progress>
			{:else}
				<span>{$t('collection.locations_not_loaded', { values: { loaded, total } })}</span>
				<button
					type="button"
					class="btn btn-sm"
					onclick={() => collection && loadLocations(collection.id)}
				>
					{$t('worldtravel.try_again')}
				</button>
			{/if}
		</div>
	{/if}
{/snippet}

{#if collection && storyMode}
	<!-- Same height as the workspace, so the story column scrolls and the map stays. -->
	<div class="flex h-[calc(100dvh-var(--navbar-height))] min-h-0 flex-col">
		{#if collection.story_preview}
			<div
				class="relative z-30 flex shrink-0 flex-wrap items-center gap-2 border-b border-base-300 bg-info/15 px-4 py-2 text-sm"
				role="status"
			>
				<EyeOutline class="h-4 w-4 shrink-0" />
				<span class="font-medium">{$t('share.story_preview_bar')}</span>
				{#if hiddenStoryGroups.length > 0}
					<span class="text-base-content/70">
						{$t('share.story_hidden_groups', { values: { groups: hiddenStoryGroups.join(', ') } })}
					</span>
				{/if}
				<a
					class="btn btn-ghost btn-xs ms-auto"
					href={`/collections/${collection.id}`}
					data-sveltekit-reload
				>
					{$t('share.back_to_plan')}
				</a>
			</div>
		{/if}
		{#if data.invite}
			<div class="shrink-0 border-b border-base-300 p-3">{@render invitation(data.invite)}</div>
		{/if}
		{@render locationsProgress(collection)}
		<div class="min-h-0 flex-1">
			<CollectionStory
				{collection}
				{dateFormat}
				shareUrl={storyShareUrl}
				signInHref={data.user
					? null
					: `/login?next=${encodeURIComponent(page.url.pathname + page.url.search)}`}
			/>
		</div>
	</div>
{:else if collection}
	<div
		class="flex h-[calc(100dvh-var(--navbar-height))] min-h-0 flex-col short:h-auto short:min-h-[calc(100dvh-var(--navbar-height))]"
	>
		{#if data.invite}
			<div class="shrink-0 border-b border-base-300 p-3">{@render invitation(data.invite)}</div>
		{:else if collection.audience?.is_guest}
			<p
				class="flex shrink-0 items-center gap-2 border-b border-base-300 bg-info/15 px-4 py-2 text-sm font-medium"
			>
				<EyeOutline class="h-4 w-4 shrink-0" />
				{$t('share.guest_bar', {
					values: { name: ownerName }
				})}
			</p>
		{/if}
		<header class="relative z-30 shrink-0 border-b border-base-300 bg-base-100">
			{#if coverImage}
				<div class="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
					<img src={coverImage.image} alt="" class="h-full w-full object-cover opacity-40" />
					<div
						class="absolute inset-0 bg-gradient-to-r rtl:bg-gradient-to-l from-base-100 from-25% via-base-100/90 to-base-100/65"
					></div>
				</div>
			{:else}
				<div class="contours absolute inset-0" aria-hidden="true"></div>
			{/if}
			<div class="relative flex items-center gap-3 px-3 pt-2 sm:gap-4 sm:px-4 sm:pt-3">
				{#if coverImage}
					<button
						type="button"
						class="relative h-16 w-24 shrink-0 cursor-pointer overflow-hidden rounded-xl shadow-sm ring-1 ring-base-content/15 max-sm:hidden"
						onclick={() => openImageModal(0)}
						aria-label={$t('collection.view_photos')}
						title={$t('collection.view_photos')}
					>
						<img src={coverImage.image} alt="" class="h-full w-full object-cover" />
						{#if heroImages.length > 1}
							<span
								class="absolute end-1 bottom-1 flex items-center gap-1 rounded-full bg-black/65 px-1.5 text-xs font-medium text-white tabular-nums"
							>
								<ImageMultiple class="h-3 w-3" />{heroImages.length}
							</span>
						{/if}
					</button>
				{:else}
					{@const Icon = isFolderView ? FolderMultiple : Airplane}
					<div class="shrink-0 rounded-xl bg-primary/10 p-2 max-sm:hidden">
						<Icon class="h-8 w-8 text-primary" />
					</div>
				{/if}
				<div class="min-w-0 flex-1">
					<h1
						class="line-clamp-2 text-xl leading-tight font-bold wrap-anywhere text-primary sm:text-2xl lg:text-3xl"
					>
						{collection.name}
					</h1>
					<div class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 sm:mt-1">
						{#if statusLabel}
							<span
								class="badge badge-sm font-medium max-sm:hidden {collection.status === 'completed'
									? 'badge-primary'
									: collection.status === 'in_progress'
										? 'badge-success'
										: 'badge-info'}">{statusLabel}</span
							>
						{/if}
						<p class="text-sm text-base-content/70">
							{#each facts as fact, index (fact.text)}<span class={fact.wide ? 'max-sm:hidden' : ''}
									>{index > 0 ? ' · ' : ''}<span>{fact.text}</span></span
								>{/each}{#if statusLabel}<span class="sm:hidden"
									>{facts.length > 0 ? ' · ' : ''}<span>{statusLabel}</span></span
								>{/if}
						</p>
						<!-- Alone on a trip, your own picture says nothing. -->
						{#if (collection.collaborators?.length ?? 0) > 1}
							{@const people = collection.collaborators ?? []}
							{@const shown = people.slice(0, people.length > 7 ? 6 : 7)}
							{@const others = people.slice(shown.length)}
							{@const otherNames = others.map(collaboratorDisplayName).join(', ')}
							<div class="flex items-center gap-1">
								{#each shown as person (person.uuid)}
									{#if canOpenProfile(person, data.user)}
										<a href={`/profile/${person.username}`} title={collaboratorLabel(person)}>
											{@render collaboratorAvatar(person)}
										</a>
									{:else}
										<div title={collaboratorLabel(person)}>
											{@render collaboratorAvatar(person)}
										</div>
									{/if}
								{/each}
								{#if others.length > 0 && canDo('share')}
									<button
										type="button"
										class="btn btn-ghost btn-xs"
										title={otherNames}
										onclick={() => openShareSheet('people')}
									>
										+{others.length}
									</button>
								{:else if others.length > 0}
									<span class="px-1 text-xs text-base-content/70" title={otherNames}>
										+{others.length}
									</span>
								{/if}
							</div>
						{/if}
					</div>
				</div>
				{#if canExportCollection}
					<div class="flex shrink-0 items-center gap-1 self-start sm:self-center">
						{#if canQuickAdd}
							{@render addMenu()}
						{/if}
						{#if canDo('edit')}
							<button
								type="button"
								class="btn btn-ghost btn-square max-sm:hidden"
								title={$t('adventures.edit_collection')}
								aria-label={$t('adventures.edit_collection')}
								onclick={() => (isCollectionModalOpen = true)}
							>
								<PencilIcon class="h-5 w-5" />
							</button>
						{/if}
						{#if canDo('share')}
							<button
								type="button"
								class="btn btn-ghost btn-square"
								title={$t('adventures.share')}
								aria-label={$t('adventures.share')}
								onclick={() => openShareSheet('people')}
							>
								<ShareVariant class="h-5 w-5" />
							</button>
						{/if}
						{#if collectionMenu.length > 0}
							<Menu label={$t('collection.more')} triggerClass="btn btn-ghost btn-square">
								{#snippet children({ close })}
									{#if coverImage}
										<!-- The thumbnail opens these on wider screens. -->
										<li class="sm:hidden">
											<button
												type="button"
												onclick={() => {
													close();
													openImageModal(0);
												}}
											>
												<ImageMultiple class="h-4 w-4 opacity-70" />
												{$t('collection.view_photos')}
											</button>
										</li>
									{/if}
									{#each collectionMenu as action (action)}
										{#if action === 'edit'}
											<!-- On a phone, Edit is here instead of beside the menu. -->
											<li class="sm:hidden">
												<button
													type="button"
													onclick={() => {
														close();
														isCollectionModalOpen = true;
													}}
												>
													<PencilIcon class="h-4 w-4 opacity-70" />
													{$t('adventures.edit_collection')}
												</button>
											</li>
										{:else if action === 'share_image'}
											<li>
												<button
													type="button"
													onclick={() => {
														close();
														isSocialShareModalOpen = true;
													}}
												>
													<ImageOutline class="h-4 w-4 opacity-70" />
													{$t('social_share.create_image')}
												</button>
											</li>
										{:else if action === 'copy_link'}
											<li>
												<button
													type="button"
													onclick={() => {
														close();
														copyCollectionLink();
													}}
												>
													<LinkVariant class="h-4 w-4 opacity-70" />
													{$t('adventures.copy_link')}
												</button>
											</li>
										{:else if action === 'download_pdf'}
											<li>
												<button
													type="button"
													onclick={() => {
														close();
														isPdfDialogOpen = true;
													}}
												>
													<FilePdfBox class="h-4 w-4 opacity-70" />
													{$t('adventures.export_pdf')}
												</button>
											</li>
										{:else if action === 'export_zip'}
											<li>
												<button
													type="button"
													disabled={isExportingZip}
													onclick={() => {
														close();
														exportZip();
													}}
												>
													<DownloadIcon class="h-4 w-4 opacity-70" />
													{$t('adventures.export_zip')}
												</button>
											</li>
										{:else if action === 'download_ics'}
											<li>
												<button
													type="button"
													disabled={isDownloadingIcs}
													onclick={() => {
														close();
														downloadCalendar();
													}}
												>
													<CalendarExport class="h-4 w-4 opacity-70" />
													{$t('calendar.download_trip_ics')}
												</button>
											</li>
										{:else if action === 'duplicate'}
											<li>
												<button
													type="button"
													disabled={isDuplicating}
													onclick={() => {
														close();
														duplicateThisCollection();
													}}
												>
													<ContentCopy class="h-4 w-4 opacity-70" />
													{isDuplicating ? '...' : $t('adventures.duplicate')}
												</button>
											</li>
										{:else if action === 'archive'}
											<li>
												<button
													type="button"
													onclick={() => {
														close();
														toggleArchived();
													}}
												>
													{#if collection!.is_archived}
														<ArchiveArrowUp class="h-4 w-4 opacity-70" />
														{$t('adventures.unarchive')}
													{:else}
														<ArchiveArrowDown class="h-4 w-4 opacity-70" />
														{$t('adventures.archive')}
													{/if}
												</button>
											</li>
										{:else if action === 'delete'}
											<li>
												<button
													type="button"
													class="text-error"
													data-umami-event="Delete Collection"
													onclick={() => {
														close();
														isDeleteDialogOpen = true;
													}}
												>
													<TrashCan class="h-4 w-4" />
													{$t('adventures.delete')}
												</button>
											</li>
										{:else if action === 'leave'}
											<li>
												<button
													type="button"
													class="text-error"
													onclick={() => {
														close();
														isLeaveDialogOpen = true;
													}}
												>
													<ExitRun class="h-4 w-4" />
													{collection!.type === 'trip'
														? $t('adventures.leave_trip')
														: $t('adventures.leave_collection')}
												</button>
											</li>
										{/if}
									{/each}
								{/snippet}
							</Menu>
						{/if}
					</div>
				{/if}
			</div>

			<div class="relative px-3 py-2 sm:px-4">
				<TabsWithMore
					tabs={viewTabs}
					value={activeTab}
					onChange={(id) => id !== activeTab && switchView(id as ViewType)}
					label={collection.name}
				/>
			</div>
		</header>
		{#if canMergeCopies}
			<!-- Once per trip opened: a member back on a trip they left may have copies to merge. -->
			{#key collection.id}
				<MergeCopiesBanner collectionId={collection.id} onmerged={refreshCollection} />
			{/key}
		{/if}
		<!-- It counts the visits to every location, so it waits for all of them. -->
		{#if activeTab === 'plan' && !locationsLoad}
			{#key collection.id}
				<TripWrapUpBanner
					{collection}
					canModify={canModifyCollection}
					canArchive={isOwner}
					canReview={canSelectItems}
					onreview={reviewUnvisited}
					onviewstory={() => switchView('story')}
					onarchive={toggleArchived}
				/>
			{/key}
		{/if}
		{@render locationsProgress(collection)}
		<!-- Main content, isolated so the map's and plan's own layers stay under the header's menus. -->
		<div
			class="isolate min-h-0 w-full flex-1 overflow-hidden px-3 py-3 max-lg:pb-0 sm:px-4 short:overflow-visible"
		>
			<div
				class={[
					'h-full min-h-0 short:h-auto short:overflow-visible',
					lockedPane ? 'overflow-hidden' : 'overflow-y-auto pb-24'
				]}
			>
				<!-- All Items View -->
				{#if currentView === 'all'}
					<div class="h-full min-h-0">
						<TripWorkspace
							bind:this={workspace}
							bind:collection
							user={data.user}
							canModify={canModifyCollection}
							folder={isFolderView}
							onstale={refreshCollection}
							locationsPending={locationsLoad !== null}
						>
							{#snippet children(filters, pickedItem)}
								{#if collection && (collection.description || collection.link)}
									<div class="mb-3 space-y-1.5 rounded-xl bg-base-200 px-3 py-2">
										<CollectionAbout {collection} />
									</div>
								{/if}
								{#if isOwner && publicLinkedPlaces.length > 0}
									<div
										role="note"
										class="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-2xl border border-base-300 bg-base-100 px-3 py-2 text-sm"
									>
										<EyeOutline class="h-4 w-4 shrink-0 text-base-content/60" />
										<span
											class="min-w-0 flex-1 text-base-content/70"
											title={publicLinkedPlaces.map((place) => place.name).join(', ')}
										>
											{$t('share.public_places_summary', {
												values: { count: publicLinkedPlaces.length }
											})}
										</span>
										<button
											type="button"
											class="btn btn-ghost btn-xs border-base-300"
											disabled={makingPlacesPrivate}
											onclick={makeLinkedPlacesPrivate}
										>
											{#if makingPlacesPrivate}
												<span class="loading loading-spinner loading-xs"></span>
											{/if}
											{$t('share.make_all_private')}
										</button>
									</div>
								{/if}
								{#if isFolderView && (collection?.locations?.length ?? 0) > 0}
									{@const total = collection?.locations?.length ?? 0}
									{@const visited = collection?.locations?.filter((l) => l.is_visited).length ?? 0}
									<div class="mb-3 flex items-center gap-3 px-1 text-sm">
										<CheckCircleOutline class="h-4 w-4 shrink-0 text-primary" />
										<span class="shrink-0">
											{$t('collection.visited_of', { values: { visited, total } })}
										</span>
										<progress
											class="progress progress-success min-w-0 flex-1"
											aria-label={$t('worldtravel.progress')}
											value={visited}
											max={total}
										></progress>
									</div>
								{/if}
								<CollectionAllItems
									bind:collection={collection!}
									user={data.user}
									{isFolderView}
									{filters}
									{pickedItem}
									showMapToggles
									canSelect={canSelectItems}
									{preselect}
									onpreselectconsumed={() => (preselect = undefined)}
									onAdd={showComposer ? openCreate : undefined}
									onAddExisting={showComposer
										? () => (linkScope = { kind: 'collection' })
										: undefined}
									on:openEdit={handleOpenEdit}
									onstale={refreshCollection}
									locationsPending={locationsLoad !== null}
								/>
							{/snippet}
						</TripWorkspace>
					</div>
				{/if}

				<!-- Day plan and read, with the map -->
				{#if currentView === 'plan' || currentView === 'read'}
					<div class="h-full min-h-0">
						<TripWorkspace
							bind:this={workspace}
							bind:collection
							user={data.user}
							canModify={canModifyCollection}
							readMode={currentView === 'read'}
							onReadMode={(read) => switchView(read ? 'read' : 'plan')}
							onOpenLink={(scope) => (linkScope = scope)}
							onstale={refreshCollection}
							locationsPending={locationsLoad !== null}
						/>
					</div>
				{/if}

				{#if currentView === 'budget'}
					<CollectionCosts {collection} currency={preferredCurrency} />
				{/if}

				<!-- Stats View -->
				{#if currentView === 'story'}
					<div class="h-full min-h-0">
						<CollectionStoryTab
							{collection}
							{dateFormat}
							{isOwner}
							onOpenShare={() => openShareSheet('story')}
						/>
					</div>
				{/if}

				{#if currentView === 'discussion'}
					<div class="h-full min-h-0 pt-1">
						<CollectionDiscussion {collection} canEdit={!!collection.audience?.can_edit} />
					</div>
				{/if}

				{#if currentView === 'stats'}
					<CollectionStats {collection} user={data.user} />
				{/if}

				<!-- Map View -->
				{#if currentView === 'map'}
					<div class="card flex h-full min-h-0 flex-col bg-base-200 shadow-xl">
						<div class="card-body flex min-h-0 flex-1 flex-col">
							<h2 class="card-title text-2xl mb-4">🗺️ {$t('navbar.map')}</h2>
							<div class="min-h-0 flex-1 overflow-hidden rounded-lg shadow-lg">
								<CollectionMap
									bind:collection
									user={data.user}
									canModify={canModifyCollection}
									embedded
									mapClass="h-full w-full"
									onstale={refreshCollection}
								/>
							</div>
						</div>
					</div>
				{/if}

				{#if currentView === 'calendar'}
					<div class="h-full min-h-0">
						<CollectionCalendar {collection} {dateFormat} />
					</div>
				{/if}

				<!-- Recommendations View -->
				{#if currentView === 'recommendations' && canModifyCollection}
					<div class="h-full min-h-0">
						<CollectionRecommendationView
							bind:collection
							user={data.user}
							onstale={refreshCollection}
						/>
					</div>
				{/if}
			</div>
		</div>
	</div>
{/if}

{#snippet addMenu()}
	<Menu label={$t('collection.add')} triggerClass="btn btn-primary max-sm:btn-square">
		{#snippet trigger()}
			<Plus class="h-5 w-5" />
			<span class="max-sm:hidden">{$t('collection.add')}</span>
		{/snippet}
		{#snippet children({ close })}
			<li>
				<button
					type="button"
					onclick={() => {
						close();
						linkScope = dayPlanner ? { kind: 'ideas' } : { kind: 'collection' };
					}}
				>
					<LinkVariant class="h-4 w-4 opacity-70" />
					{$t('itinerary.add_existing')}
				</button>
			</li>
			<li class="menu-title pt-2">{$t('collection.create_new')}</li>
			<li>
				<button
					type="button"
					onclick={() => {
						close();
						openCreate('location');
					}}
				>
					<MapMarkerOutline class="h-4 w-4 opacity-70" />
					{$t('locations.location')}
				</button>
			</li>
			{#if !isFolderView}
				<li>
					<button
						type="button"
						onclick={() => {
							close();
							openCreate('lodging');
						}}
					>
						<BedOutline class="h-4 w-4 opacity-70" />
						{$t('adventures.lodging')}
					</button>
				</li>
				<li>
					<button
						type="button"
						onclick={() => {
							close();
							openCreate('transportation');
						}}
					>
						<CarOutline class="h-4 w-4 opacity-70" />
						{$t('adventures.transportation')}
					</button>
				</li>
			{/if}
			<li>
				<button
					type="button"
					onclick={() => {
						close();
						openCreate('note');
					}}
				>
					<NoteTextOutline class="h-4 w-4 opacity-70" />
					{$t('adventures.note')}
				</button>
			</li>
			<li>
				<button
					type="button"
					onclick={() => {
						close();
						openCreate('checklist');
					}}
				>
					<CheckboxMarkedOutline class="h-4 w-4 opacity-70" />
					{$t('adventures.checklist')}
				</button>
			</li>
		{/snippet}
	</Menu>
{/snippet}

<svelte:head>
	<title>{collection?.name || $t('adventures.collection')} · AdventureLog</title>
	{#if data.shareMeta}
		<meta name="description" content={data.shareMeta.description} />
		<meta property="og:title" content={data.shareMeta.title} />
		<meta property="og:description" content={data.shareMeta.description} />
		<meta property="og:image" content={data.shareMeta.imageUrl} />
		<meta property="og:url" content={data.shareMeta.pageUrl} />
		<meta property="og:type" content="website" />
		<meta name="twitter:card" content="summary_large_image" />
		<meta name="twitter:title" content={data.shareMeta.title} />
		<meta name="twitter:description" content={data.shareMeta.description} />
		<meta name="twitter:image" content={data.shareMeta.imageUrl} />
	{:else}
		<meta name="description" content="View collection details and locations" />
	{/if}
</svelte:head>
