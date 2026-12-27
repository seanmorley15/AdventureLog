<script lang="ts">
	import EditorSection from './shared/EditorSection.svelte';
	import { apiErrorMessage } from '#lib/api/index.js';
	import type { ContentImage, ImageSource, PlaceSearchResult } from '#lib/types.js';
	import { normalizeContentImage } from '#lib/images.js';
	import { extractGooglePhotoUrls } from '#lib/map/places.js';
	import { createEventDispatcher, onMount, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import { deserialize } from '$app/forms';

	// Icons
	import Star from '~icons/mdi/star';
	import Crown from '~icons/mdi/crown';
	import TrashIcon from '~icons/mdi/delete';
	import CheckIcon from '~icons/mdi/check';
	import CloseIcon from '~icons/mdi/close';
	import ImageIcon from '~icons/mdi/image';
	import GoogleIcon from '~icons/mdi/google';

	import { addToast } from '#lib/toasts.js';
	import { deferredDelete, hideFromList } from '#lib/deferred-delete.js';
	import { startJob, waitForJob } from '#lib/jobs.js';
	import ImmichSelect from './ImmichSelect.svelte';
	import ImageFrame from './ImageFrame.svelte';
	import PlaceSearchField from './shared/PlaceSearchField.svelte';

	// Component state
	let fileInput: HTMLInputElement | undefined = $state();
	let url: string = $state('');
	let imageSearch: string = $state('');
	let imageError: string = $state('');
	let wikiImageError: string = $state('');
	let isLoading: boolean = $state(false);
	let importingGooglePhotos = $state(false);
	let googlePhotoError = $state('');
	let deselectedGooglePhotoUrls = $state(new Set<string>());

	// Wikipedia image selection
	let wikiImageResults: Array<{
		source: string;
		width: number;
		height: number;
		title: string;
		type: string;
	}> = $state([]);

	const dispatch = createEventDispatcher<{
		imagesUpdated: ContentImage[];
	}>();

	// Helper functions
	function createImageFromData(
		data: Partial<ContentImage> & Pick<ContentImage, 'id' | 'image'>
	): ContentImage {
		return normalizeContentImage({
			...data,
			is_primary: data.is_primary ?? false
		});
	}

	function updateImagesList(newImage: ContentImage) {
		images = [...images, newImage];
		dispatch('imagesUpdated', images);
	}

	// API calls
	async function uploadImageToServer(
		file: File,
		options: { source?: ImageSource; sourceUrl?: string; immichId?: string } = {}
	) {
		if (!objectId) {
			console.error('Cannot upload image: objectId is not set');
			addToast('error', 'Cannot upload image: location must be saved first');
			return null;
		}

		const formData = new FormData();
		formData.append('image', file);
		formData.append('object_id', objectId);
		formData.append('content_type', contentType);
		if (options.source) {
			formData.append('source', options.source);
		}
		if (options.sourceUrl) {
			formData.append('source_url', options.sourceUrl);
		}
		if (options.immichId) {
			formData.append('immich_id', options.immichId);
		}

		try {
			const res = await fetch(`/locations?/image`, {
				method: 'POST',
				credentials: 'same-origin',
				body: formData
			});

			if (res.ok) {
				const newData = deserialize(await res.text()) as {
					data: Partial<ContentImage> & { id: string; image: string; error?: string };
				};
				// Check if the server action returned an error
				if (newData.data && newData.data.error) {
					console.error('Image upload server error:', newData.data.error);
					addToast('error', String(newData.data.error));
					return null;
				}
				if (!newData.data || !newData.data.id || !newData.data.image) {
					console.error('Image upload returned incomplete data:', newData.data);
					addToast('error', 'Image upload failed - incomplete response');
					return null;
				}
				return createImageFromData(newData.data);
			} else {
				throw new Error('Upload failed');
			}
		} catch (error) {
			console.error('Upload error:', error);
			return null;
		}
	}

	interface Props {
		// Props
		images?: ContentImage[];
		objectId?: string;
		contentType?: string; // 'location', 'adventure', 'collection', etc.
		defaultSearchTerm?: string;
		immichIntegration?: boolean;
		copyImmichLocally?: boolean;
		defaultDate?: string;
		/** The zone `defaultDate` is a day in, for the Immich date search. */
		timezone?: string | null;
		/** Google photo URLs from place search; imported only when the user chooses. */
		pendingGooglePhotoUrls?: string[];
		/** Offer to find a place and its Google photos. */
		placePhotoSearch?: boolean;
		// Import temporary recommendation images (id starting with 'rec-') once objectId is available
		importInProgress?: boolean;
		/** Offer "Make primary" (not on a visit's photos, which are never a cover). */
		allowPrimary?: boolean;
	}

	let {
		images = $bindable([]),
		objectId = '',
		contentType = 'location',
		defaultSearchTerm = '',
		immichIntegration = false,
		copyImmichLocally = false,
		defaultDate = '',
		timezone = null,
		pendingGooglePhotoUrls = $bindable([]),
		placePhotoSearch = false,
		importInProgress = $bindable(false),
		allowPrimary = true
	}: Props = $props();

	const uid = $props.id();
	// Prefilled with the item's name; searching waits for the person.
	let placeQuery = $state(untrack(() => defaultSearchTerm));
	let placeSearch: ReturnType<typeof PlaceSearchField> | undefined = $state();
	let noPlacePhotos = $state(false);

	function showPlacePhotos(place: PlaceSearchResult) {
		placeQuery = place.name;
		pendingGooglePhotoUrls = extractGooglePhotoUrls(place.photos);
		deselectedGooglePhotoUrls = new Set();
		googlePhotoError = '';
		noPlacePhotos = pendingGooglePhotoUrls.length === 0;
	}

	// A location's gallery also holds its visits' photos; those are managed on their visit.
	let shownImages = $derived(images.filter((image) => !image.visit));

	$effect.pre(() => {
		if (defaultSearchTerm && !imageSearch) {
			imageSearch = defaultSearchTerm;
		}
	});

	async function importPrefilledImagesIfNeeded() {
		if (importInProgress) return;
		if (!objectId || !images || images.length === 0) return;
		const prefilled = images.filter((img) => img.id && img.id.startsWith('rec-'));
		if (prefilled.length === 0) return;

		importInProgress = true;
		for (const img of prefilled) {
			try {
				const res = await fetch(img.image);
				if (!res.ok) throw new Error('Failed to fetch image');
				const blob = await res.blob();
				const file = new File([blob], 'image.jpg', { type: blob.type || 'image/jpeg' });

				const newImage = await uploadImageToServer(file, { source: 'google' });
				if (newImage) {
					images = images.map((i) => (i.id === img.id ? newImage : i));
					dispatch('imagesUpdated', images);
					addToast('success', $t('adventures.image_upload_success'));
				} else {
					throw new Error('Upload failed');
				}
			} catch (err) {
				console.error('Error importing prefilled image:', err);
				addToast('error', $t('adventures.image_upload_error'));
			}
		}
		importInProgress = false;
	}

	onMount(() => {
		importPrefilledImagesIfNeeded();
		return imageDeletes.listen();
	});

	async function fetchImageFromUrl(imageUrl: string): Promise<Blob | null> {
		try {
			// Use backend proxy to avoid CORS issues with external URLs (Wikipedia, etc.)
			const res = await fetch('/api/images/fetch-from-url/', {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ url: imageUrl })
			});
			if (!res.ok) {
				let errorMsg = 'Failed to fetch image';
				try {
					const errorData = await res.json();
					errorMsg = apiErrorMessage(errorData, errorMsg);
				} catch {
					// Response wasn't JSON (e.g. timeout), use default message
				}
				throw new Error(errorMsg);
			}
			return await res.blob();
		} catch (error) {
			console.error('Fetch error:', error);
			return null;
		}
	}

	// Image event handlers
	async function handleMultipleFiles(event: Event) {
		const files = (event.target as HTMLInputElement).files;
		if (!files) return;

		isLoading = true;
		imageError = '';

		try {
			let uploaded = 0;
			for (const file of files) {
				const newImage = await uploadImageToServer(file);
				if (newImage) {
					updateImagesList(newImage);
					uploaded++;
				}
			}
			// A refused file has already said why.
			if (uploaded > 0) addToast('success', $t('adventures.image_upload_success'));
		} catch (error) {
			addToast('error', $t('adventures.image_upload_error'));
			imageError = $t('adventures.image_upload_error');
		} finally {
			isLoading = false;
			if (fileInput) fileInput.value = '';
		}
	}

	async function handleUrlUpload() {
		if (!url.trim()) return;

		isLoading = true;
		imageError = '';

		try {
			const blob = await fetchImageFromUrl(url);
			if (!blob) {
				imageError = $t('adventures.no_image_url');
				return;
			}

			const file = new File([blob], 'image.jpg', { type: 'image/jpeg' });
			const newImage = await uploadImageToServer(file, { source: 'url', sourceUrl: url.trim() });

			if (newImage) {
				updateImagesList(newImage);
				addToast('success', $t('adventures.image_upload_success'));
				url = '';
			} else {
				throw new Error('Upload failed');
			}
		} catch (error) {
			imageError = $t('adventures.image_fetch_failed');
			addToast('error', $t('adventures.image_upload_error'));
		} finally {
			isLoading = false;
		}
	}

	async function handleWikiImageSearch() {
		if (!imageSearch.trim()) return;

		isLoading = true;
		wikiImageError = '';

		try {
			const res = await fetch(
				`/api/places/images/?name=${encodeURIComponent(imageSearch)}&lang=${$locale || 'en'}`
			);
			const data = await res.json();

			if (!res.ok || !data.images || data.images.length === 0) {
				wikiImageError = $t('adventures.image_fetch_failed');
				return;
			}

			// Store results to display inline (deduplicated by source)
			{
				const seen = new Set();
				wikiImageResults = (data.images || []).filter((img: { source: unknown }) => {
					if (!img || !img.source) return false;
					if (seen.has(img.source)) return false;
					seen.add(img.source);
					return true;
				});
			}
		} catch (error) {
			wikiImageError = $t('adventures.wiki_image_error');
			addToast('error', $t('adventures.image_upload_error'));
		} finally {
			isLoading = false;
		}
	}

	async function selectWikiImage(imageUrl: string) {
		isLoading = true;

		try {
			const blob = await fetchImageFromUrl(imageUrl);
			if (!blob) {
				wikiImageError = $t('adventures.image_fetch_failed');
				isLoading = false;
				return;
			}

			const file = new File([blob], `${imageSearch}.jpg`, { type: 'image/jpeg' });
			const newImage = await uploadImageToServer(file, {
				source: 'wikipedia',
				sourceUrl: imageUrl
			});

			if (newImage) {
				updateImagesList(newImage);
				addToast('success', $t('adventures.image_upload_success'));
				// Keep results open to allow adding multiple images
			} else {
				throw new Error('Upload failed');
			}
		} catch (error) {
			wikiImageError = $t('adventures.wiki_image_error');
			addToast('error', $t('adventures.image_upload_error'));
		} finally {
			isLoading = false;
		}
	}

	async function makePrimaryImage(imageId: string) {
		try {
			const res = await fetch(`/api/images/${imageId}/toggle-primary/`, {
				method: 'POST'
			});

			if (res.ok) {
				images = images.map((image) => ({
					...image,
					is_primary: image.id === imageId
				}));
				dispatch('imagesUpdated', images);
				addToast('success', $t('adventures.primary_image_updated'));
			} else {
				throw new Error('Failed to update primary image');
			}
		} catch (error) {
			console.error('Error in makePrimaryImage:', error);
			addToast('error', $t('adventures.primary_image_update_failed'));
		}
	}

	// Removing an image hides it at once with an Undo toast; the DELETE goes out when the toast goes.
	const imageDeletes = deferredDelete<ContentImage & { id: string }>({
		url: (image) => `/api/images/${image.id}/`,
		hide: (image) =>
			hideFromList(
				image,
				() => images as (ContentImage & { id: string })[],
				(next) => {
					images = next;
					dispatch('imagesUpdated', images);
				}
			),
		// Tell the parent again once the DELETE is done: a parent that re-reads from the server
		// (the planner, after a visit photo changes) then no longer gets the photo back.
		onDeleted: () => dispatch('imagesUpdated', images),
		message: () => $t('adventures.image_removed'),
		undoLabel: () => $t('collection.undo'),
		failedMessage: () => $t('adventures.image_remove_failed')
	});

	function removeImage(image: ContentImage) {
		if (image.id) imageDeletes.remove(image as ContentImage & { id: string });
	}

	function handleImmichImageSaved(event: CustomEvent) {
		const newImage = createImageFromData(event.detail);
		updateImagesList(newImage);
		addToast('success', $t('adventures.image_upload_success'));
	}

	async function handleImmichLocalImage(event: CustomEvent<{ file: File; immichId: string }>) {
		if (!objectId) {
			addToast('error', $t('adventures.image_upload_error'));
			return;
		}

		isLoading = true;
		imageError = '';

		try {
			const newImage = await uploadImageToServer(event.detail.file, {
				source: 'immich',
				immichId: event.detail.immichId
			});
			if (newImage) {
				updateImagesList(newImage);
				addToast('success', $t('adventures.image_upload_success'));
			} else {
				throw new Error('Upload failed');
			}
		} catch (error) {
			console.error('Immich local upload error:', error);
			imageError = $t('adventures.image_fetch_failed');
			addToast('error', $t('adventures.image_upload_error'));
		} finally {
			isLoading = false;
		}
	}

	function toggleGooglePhotoSelection(url: string) {
		// Plain Sets in $state aren't deeply reactive; assign a fresh Set to trigger updates.
		const next = new Set(deselectedGooglePhotoUrls);
		if (next.has(url)) {
			next.delete(url);
		} else {
			next.add(url);
		}
		deselectedGooglePhotoUrls = next;
	}

	async function importGooglePhotos(urls: string[]) {
		if (!objectId || urls.length === 0) return;

		importingGooglePhotos = true;
		importInProgress = true;
		googlePhotoError = '';

		try {
			// The images are downloaded by a background job. Follow it, then load what it created.
			const started = await startJob('/api/images/import-from-urls/', {
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					content_type: contentType,
					object_id: objectId,
					urls,
					source: 'google'
				})
			});
			const finished = await waitForJob(started.id);
			const createdIds: string[] = finished.result?.created_ids ?? [];
			const created = (
				await Promise.all(
					createdIds.map(async (id) => {
						const res = await fetch(`/api/images/${id}/`);
						return res.ok ? ((await res.json()) as ContentImage) : null;
					})
				)
			).filter((img): img is ContentImage => img !== null);

			if (created.length > 0) {
				const existingIds = new Set(images.map((img) => img.id));
				const imported = created
					.filter((img) => !existingIds.has(img.id))
					.map((img) => createImageFromData(img));
				images = [...images, ...imported];
				dispatch('imagesUpdated', images);
				addToast('success', $t('adventures.google_photos_import_success'));
			}

			const importedUrls = new Set(urls);
			pendingGooglePhotoUrls = pendingGooglePhotoUrls.filter((url) => !importedUrls.has(url));
		} catch {
			googlePhotoError = $t('adventures.google_photos_import_error');
			addToast('warning', $t('adventures.google_photos_import_error'));
		} finally {
			importingGooglePhotos = false;
			importInProgress = false;
		}
	}

	function importAllGooglePhotos() {
		void importGooglePhotos([...pendingGooglePhotoUrls]);
	}

	function importSelectedGooglePhotos() {
		void importGooglePhotos([...selectedGooglePhotoUrls]);
	}
	$effect(() => {
		if (pendingGooglePhotoUrls.length === 0) {
			deselectedGooglePhotoUrls = new Set();
		}
	});
	let selectedGooglePhotoUrls = $derived(
		pendingGooglePhotoUrls.filter((url) => !deselectedGooglePhotoUrls.has(url))
	);
	// React to objectId becoming available later
	$effect(() => {
		if (objectId) {
			importPrefilledImagesIfNeeded();
		}
	});
</script>

<EditorSection title={$t('adventures.image_management')} icon={ImageIcon}>
	<!-- Upload Options Grid -->
	<div class="grid gap-4 lg:grid-cols-2 mb-6">
		<!-- File Upload -->
		<div class="bg-base-200/40 p-4 rounded-lg border border-base-300">
			<h4 class="font-medium mb-3 text-base-content/70">
				{$t('adventures.upload_from_device')}
			</h4>
			<input
				type="file"
				bind:this={fileInput}
				class="file-input w-full"
				accept="image/*"
				multiple
				disabled={isLoading}
				onchange={handleMultipleFiles}
			/>
		</div>

		<!-- URL Upload -->
		<div class="bg-base-200/40 p-4 rounded-lg border border-base-300">
			<h4 class="font-medium mb-3 text-base-content/70">
				{$t('adventures.upload_from_url')}
			</h4>
			<div class="flex gap-2">
				<input
					type="url"
					bind:value={url}
					class="input flex-1"
					placeholder="https://example.com/image.jpg"
					disabled={isLoading}
				/>
				<button
					class="btn btn-primary btn-sm"
					disabled={isLoading || !url.trim()}
					onclick={handleUrlUpload}
				>
					{#if isLoading}<span class="loading loading-spinner loading-xs"></span>{/if}
					{$t('adventures.fetch_image')}
				</button>
			</div>
			{#if imageError}
				<div class="alert alert-error mt-2 py-2">
					<span class="text-sm">{imageError}</span>
				</div>
			{/if}
		</div>

		<!-- Wikipedia Search -->
		<div class="bg-base-200/40 p-4 rounded-lg border border-base-300">
			<h4 class="font-medium mb-3 text-base-content/70">
				{$t('adventures.wikipedia')}
			</h4>
			<div class="flex gap-2">
				<input
					type="text"
					bind:value={imageSearch}
					class="input flex-1"
					placeholder={$t('adventures.search_wikipedia_images')}
					disabled={isLoading}
				/>
				<button
					class="btn btn-primary btn-sm"
					disabled={isLoading || !imageSearch.trim()}
					onclick={handleWikiImageSearch}
				>
					{#if isLoading}<span class="loading loading-spinner loading-xs"></span>{/if}
					{$t('navbar.search')}
				</button>
			</div>
			{#if wikiImageError}
				<div class="alert alert-error mt-2 py-2">
					<span class="text-sm">{wikiImageError}</span>
				</div>
			{/if}

			<!-- Wikipedia Image Results (Inside Box) -->
			{#if wikiImageResults.length > 0}
				<div class="mt-4">
					<div class="flex items-center justify-between mb-3">
						<span class="text-sm text-base-content/70">
							{$t('adventures.wiki_results_found', {
								values: { count: wikiImageResults.length, query: imageSearch }
							})}
						</span>
						<button
							class="btn btn-ghost btn-xs"
							onclick={() => {
								wikiImageResults = [];
								imageSearch = defaultSearchTerm;
							}}
						>
							<CloseIcon class="h-4 w-4" />
						</button>
					</div>
					<div class="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-96 overflow-y-auto">
						{#each wikiImageResults as result, i (result.source + '-' + i)}
							<button
								type="button"
								class="card bg-base-100 border border-base-300 hover:border-primary hover:shadow-lg transition-all duration-200 cursor-pointer group"
								onclick={() => selectWikiImage(result.source)}
								disabled={isLoading}
							>
								<figure class="aspect-square bg-base-200 overflow-hidden">
									<img
										src={result.source}
										alt={result.title}
										class="w-full h-full object-cover transition-transform group-hover:scale-105"
										loading="lazy"
									/>
								</figure>
								<div class="card-body p-2">
									<h4 class="text-xs font-medium line-clamp-1 text-start" title={result.title}>
										{result.title}
									</h4>
									<div class="text-xs text-base-content/70 flex items-center justify-between gap-1">
										<span class="truncate">{result.width} × {result.height}</span>
									</div>
								</div>
								<div
									class="absolute inset-0 bg-primary/10 opacity-0 group-hover:opacity-100 transition-opacity duration-200 flex items-center justify-center rounded-2xl"
								>
									<div class="btn btn-primary btn-sm gap-2">
										<CheckIcon class="h-4 w-4" />
										{$t('adventures.select')}
									</div>
								</div>
							</button>
						{/each}
					</div>
				</div>
			{/if}
		</div>

		{#if placePhotoSearch}
			<div class="bg-base-200/40 p-4 rounded-lg border border-base-300">
				<h4 class="font-medium mb-3 text-base-content/70">
					{$t('adventures.google_photos')}
				</h4>
				<div class="flex items-start gap-2">
					<div class="min-w-0 flex-1">
						<PlaceSearchField
							bind:this={placeSearch}
							id="{uid}-place"
							bind:value={placeQuery}
							label={$t('adventures.search_location')}
							placeholder={$t('place_search.location_placeholder')}
							onpick={showPlacePhotos}
							onclear={() => {
								placeQuery = '';
								noPlacePhotos = false;
								pendingGooglePhotoUrls = [];
							}}
						>
							{#snippet empty(outcome)}
								{#if outcome || noPlacePhotos}
									<p class="mt-2 text-sm text-base-content/70" role="status">
										{outcome === 'failed'
											? $t('map.search_error')
											: outcome === 'none'
												? $t('map.no_results')
												: $t('adventures.google_photos_none_found')}
									</p>
								{/if}
							{/snippet}
						</PlaceSearchField>
					</div>
					<button
						type="button"
						class="btn btn-primary h-12"
						disabled={placeQuery.trim().length < 3}
						onclick={() => placeSearch?.search()}
					>
						{$t('navbar.search')}
					</button>
				</div>
			</div>
		{/if}

		<!-- Immich Integration -->
		{#if immichIntegration}
			<div class="bg-base-200/40 p-4 rounded-lg border border-base-300">
				<h4 class="font-medium mb-3 text-base-content/70">
					{$t('immich.immich')}
				</h4>
				<ImmichSelect
					{objectId}
					{contentType}
					{copyImmichLocally}
					{defaultDate}
					{timezone}
					on:localImage={handleImmichLocalImage}
					on:remoteImmichSaved={handleImmichImageSaved}
				/>
			</div>
		{/if}
	</div>

	{#if pendingGooglePhotoUrls.length > 0}
		<div class="bg-base-200/40 p-4 rounded-lg border border-base-300 mb-6 relative">
			<div class="flex items-center gap-3 mb-3">
				<div class="p-2 bg-primary/10 rounded-lg">
					<GoogleIcon class="w-5 h-5 text-primary" />
				</div>
				<div class="flex-1">
					<h4 class="font-medium text-base-content/70">
						{$t('adventures.google_photos_available', {
							values: { count: pendingGooglePhotoUrls.length }
						})}
					</h4>
					<p class="text-sm text-base-content/70">
						{$t('adventures.google_photos_select_hint')}
					</p>
				</div>
			</div>

			<div class="relative mb-4">
				<div
					class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2 transition-opacity duration-200 {importingGooglePhotos
						? 'opacity-40 pointer-events-none'
						: ''}"
				>
					{#each pendingGooglePhotoUrls as url, i (url + '-' + i)}
						<button
							type="button"
							class="relative aspect-square overflow-hidden rounded-lg border-2 transition-all cursor-pointer group {!deselectedGooglePhotoUrls.has(
								url
							)
								? 'border-primary ring-2 ring-primary/30'
								: 'border-base-300 opacity-70 hover:opacity-100'}"
							onclick={() => toggleGooglePhotoSelection(url)}
							disabled={importingGooglePhotos}
						>
							<img
								src={url}
								alt={$t('adventures.google_place_alt')}
								class="w-full h-full object-cover"
								loading="lazy"
							/>
							{#if !deselectedGooglePhotoUrls.has(url)}
								<div
									class="absolute top-1 end-1 bg-primary text-primary-content rounded-full p-0.5"
								>
									<CheckIcon class="h-3 w-3" />
								</div>
							{/if}
						</button>
					{/each}
				</div>

				{#if importingGooglePhotos}
					<div
						class="absolute inset-0 flex flex-col items-center justify-center gap-3 rounded-lg bg-base-100/60 backdrop-blur-[2px]"
						role="status"
						aria-live="polite"
					>
						<span class="loading loading-spinner loading-md text-primary"></span>
						<span class="text-sm font-medium text-base-content/70">
							{$t('adventures.google_photos_importing')}
						</span>
					</div>
				{/if}
			</div>

			<div class="flex flex-wrap gap-2">
				<button
					type="button"
					class="btn btn-primary btn-sm"
					disabled={importingGooglePhotos || !objectId || pendingGooglePhotoUrls.length === 0}
					onclick={importAllGooglePhotos}
				>
					{$t('adventures.google_photos_import_all')}
				</button>
				<button
					type="button"
					class="btn btn-outline btn-sm"
					disabled={importingGooglePhotos || !objectId || selectedGooglePhotoUrls.length === 0}
					onclick={importSelectedGooglePhotos}
				>
					{$t('adventures.google_photos_import_selected')}
				</button>
			</div>

			{#if !objectId}
				<p class="text-sm text-caution mt-2">Save the item first to import Google photos.</p>
			{/if}

			{#if googlePhotoError}
				<div class="alert alert-error mt-2 py-2">
					<span class="text-sm">{googlePhotoError}</span>
				</div>
			{/if}
		</div>
	{/if}

	<!-- Image Gallery -->
	{#if shownImages.length > 0}
		<div class="divider">{$t('adventures.current_images')}</div>
		<div class="grid gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
			{#each shownImages as image, i (image.id ?? image.image ?? `img-${i}`)}
				<div class="relative group">
					<ImageFrame
						source={image.source}
						showSourceBadge
						className="aspect-square overflow-hidden rounded-lg bg-base-200 border border-base-300"
					>
						<img
							src={image.image}
							alt={$t('adventures.uploaded_content_alt')}
							class="w-full h-full object-cover transition-transform group-hover:scale-105"
							loading="lazy"
						/>
						{#snippet overlays()}
							<div>
								{#if image.is_primary}
									<div
										class="absolute top-2 start-2 bg-warning text-warning-content rounded-full p-1 shadow-lg"
									>
										<Crown class="h-4 w-4" />
									</div>
								{/if}
							</div>
						{/snippet}
					</ImageFrame>

					<div
						class="absolute inset-0 flex items-end justify-center gap-2 rounded-lg bg-gradient-to-t from-black/70 via-transparent to-transparent p-2 transition-all duration-200 sm:pointer-fine:items-center sm:pointer-fine:bg-black/60 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 [@media(pointer:coarse)]:opacity-100"
					>
						{#if allowPrimary && !image.is_primary}
							<button
								type="button"
								class="btn btn-success btn-sm"
								aria-label={$t('adventures.image_make_primary')}
								onclick={() => image.id && makePrimaryImage(image.id)}
								disabled={!image.id}
							>
								<Star class="h-4 w-4" />
								{$t('adventures.image_make_primary')}
							</button>
						{/if}

						<button
							type="button"
							class="btn btn-error btn-sm"
							aria-label={$t('adventures.image_remove')}
							onclick={() => removeImage(image)}
							disabled={!image.id}
						>
							<TrashIcon class="h-4 w-4" />
							{$t('adventures.image_remove')}
						</button>
					</div>
				</div>
			{/each}
		</div>
	{:else}
		<div class="bg-base-200/50 rounded-lg p-8 text-center">
			<div class="text-base-content/70 mb-2">{$t('adventures.no_images_uploaded_yet')}</div>
			<div class="text-sm text-base-content/70">
				{$t('adventures.upload_first_image')}
			</div>
		</div>
	{/if}
</EditorSection>
