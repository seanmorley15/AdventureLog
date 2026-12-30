<script lang="ts">
	import type { Attachment, ContentImage, User } from '#lib/types.js';
	import { createEventDispatcher, onMount, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';

	import { addToast } from '#lib/toasts.js';
	import DialogBody from './DialogBody.svelte';
	import ImageManagement from '../ImageManagement.svelte';
	import { parseImmichIntegration } from '#lib/integrations.js';
	import AttachmentManagement from '../AttachmentManagement.svelte';

	interface Props {
		// Props
		images?: ContentImage[];
		attachments?: Attachment[];
		itemName?: string;
		itemId?: string;
		contentType?: 'location' | 'lodging' | 'transportation' | '';
		user?: User | null;
		start_date?: string | null;
		end_date?: string | null;
		pendingGooglePhotoUrls?: string[];
		/** Off where tabs lead back. */
		showBack?: boolean;
		/** The day the Immich picker opens on. */
		defaultDate?: string;
		/** The main button, when another step follows. */
		doneLabel?: string;
		/** More sections, below photos and files. */
		children?: Snippet;
	}

	let {
		images = $bindable([]),
		attachments = $bindable([]),
		itemName = '',
		itemId = '',
		contentType = 'location',
		user = null,
		start_date = null,
		end_date = null,
		pendingGooglePhotoUrls = $bindable([]),
		showBack = true,
		defaultDate = '',
		doneLabel = $t('adventures.done'),
		children
	}: Props = $props();

	// Component state
	let immichIntegration: boolean = $state(false);
	let googlePhotos: boolean = $state(false);
	let copyImmichLocally: boolean = $state(false);
	let importInProgress: boolean = $state(false);

	const dispatch = createEventDispatcher();

	// Navigation handlers
	function handleBack() {
		dispatch('back');
	}

	function handleClose() {
		dispatch('close');
	}

	function handleImagesUpdated(event: CustomEvent<ContentImage[]>) {
		images = event.detail;
	}

	function handleAttachmentsUpdated(event: CustomEvent<Attachment[]>) {
		attachments = event.detail;
	}

	// Lifecycle
	onMount(async () => {
		try {
			const res = await fetch('/api/integrations');

			if (res.ok) {
				const data = await res.json();

				// Google photos are found by searching places, which Photon takes over where it is set.
				googlePhotos = Boolean(data.google_maps && !data.photon);

				// Check Immich integration
				const immich = parseImmichIntegration(data.immich);
				if (immich.enabled) {
					immichIntegration = true;
					copyImmichLocally = immich.copyLocally;
				}
			} else if (res.status !== 404) {
				addToast('error', $t('immich.integration_fetch_error'));
			}
		} catch (error) {
			console.error('Error checking integrations:', error);
		}
	});
</script>

<DialogBody>
	<div class="space-y-4">
		<!-- Image Management Section -->
		<ImageManagement
			bind:images
			bind:pendingGooglePhotoUrls
			objectId={itemId}
			{contentType}
			defaultSearchTerm={itemName}
			{immichIntegration}
			placePhotoSearch={googlePhotos && (contentType === 'location' || contentType === 'lodging')}
			{copyImmichLocally}
			{defaultDate}
			on:imagesUpdated={handleImagesUpdated}
			bind:importInProgress
		/>

		<!-- Attachment Management Section -->
		<AttachmentManagement
			bind:attachments
			{itemId}
			{contentType}
			on:attachmentsUpdated={handleAttachmentsUpdated}
			{start_date}
			{end_date}
			{user}
		/>
		{@render children?.()}
	</div>

	{#snippet footer()}
		{#if showBack}
			<button class="btn btn-outline" onclick={handleBack} disabled={importInProgress}>
				{$t('adventures.back')}
			</button>
		{/if}
		<button class="btn btn-primary" onclick={handleClose} disabled={importInProgress}>
			{doneLabel}
		</button>
	{/snippet}
</DialogBody>
