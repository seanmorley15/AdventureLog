<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { apiErrorMessage } from '#lib/api/index.js';
	import type { MemberLeavePreview } from '#lib/traveler-impact.js';
	import { addToast } from '#lib/toasts.js';
	import AlertTriangle from '~icons/mdi/alert';

	interface Props {
		collectionId: string;
		/** Words the dialog for a trip or a folder ("collection"). */
		kind?: 'trip' | 'folder';
		onclose: () => void;
		onleft: (collectionId: string) => void;
	}

	let { collectionId, kind = 'folder', onclose, onleft }: Props = $props();

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `leave-dialog-${uid}`;
	let locations = $state(0);
	let othersUploads = $state(0);
	let myUploads = $state(0);
	let keepCopies = $state(true);
	// Your photos, files and activities on visits others stay on: moved into your copies by default.
	let takeUploads = $state(true);
	// Taking them needs copies to take them into.
	const offerTakeUploads = $derived(myUploads > 0 && (locations === 0 || keepCopies));
	let busy = $state(false);
	// Leaving waits for the preview, so the copies choice and warning are always seen.
	let previewState = $state<'loading' | 'ready' | 'error'>('loading');
	let previewError = $state('');
	let leaving = false;

	async function loadPreview() {
		previewState = 'loading';
		try {
			const res = await fetch(`/api/collections/${collectionId}/leave-preview/`);
			const data = await res.json().catch(() => ({}));
			if (!res.ok) {
				previewError = apiErrorMessage(data, $t('share.update_failed'));
				previewState = 'error';
				return;
			}
			const preview = data as MemberLeavePreview;
			locations = preview.locations;
			othersUploads = preview.others_uploads;
			myUploads = preview.my_uploads ?? 0;
			previewState = 'ready';
		} catch {
			previewError = $t('share.update_failed');
			previewState = 'error';
		}
	}

	onMount(() => {
		dialog?.showModal();
		loadPreview();
	});

	async function leave() {
		if (leaving || previewState !== 'ready') return;
		leaving = true;
		busy = true;
		try {
			const res = await fetch(`/api/collections/${collectionId}/leave/`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					keep_copies: locations === 0 ? true : keepCopies,
					take_uploads: offerTakeUploads ? takeUploads : false
				})
			});
			if (res.ok) {
				// Say how many copies they now have, from the preview the leave went by (the leave
				// itself answers 204, with no counts).
				const copied = keepCopies ? locations : 0;
				if (copied > 0) {
					addToast('success', $t('adventures.left_copied', { values: { count: copied } }));
				} else {
					addToast('info', $t('adventures.left_collection_message'));
				}
				onleft(collectionId);
				onclose();
			} else {
				const data = await res.json().catch(() => ({}));
				addToast('error', apiErrorMessage(data, $t('share.update_failed')));
			}
		} finally {
			leaving = false;
			busy = false;
		}
	}
</script>

<dialog bind:this={dialog} class="modal" aria-labelledby={titleId} {onclose}>
	<div class="modal-box max-w-md">
		<h3 id={titleId} class="flex items-center gap-2 text-xl font-bold">
			<AlertTriangle class="h-6 w-6 text-warning" />
			{kind === 'trip' ? $t('adventures.leave_trip') : $t('adventures.leave_collection')}
		</h3>
		<p class="py-3 text-base-content/70">
			{kind === 'trip'
				? $t('adventures.leave_trip_warning')
				: $t('adventures.leave_collection_warning')}
		</p>

		{#if previewState === 'error'}
			<div role="alert" class="alert alert-error alert-soft mt-3 text-sm">
				<span>{previewError}</span>
				<button class="btn btn-sm" onclick={loadPreview}>{$t('adventures.leave_retry')}</button>
			</div>
		{/if}

		{#if locations > 0}
			<label class="label cursor-pointer justify-start gap-3">
				<input type="checkbox" class="checkbox checkbox-primary" bind:checked={keepCopies} />
				<span class="text-sm">
					{$t('adventures.leave_keep_copies', { values: { count: locations } })}
				</span>
			</label>
			{#if !keepCopies}
				<p class="text-sm text-base-content/70">{$t('adventures.leave_copies_off')}</p>
			{/if}
		{/if}

		{#if offerTakeUploads}
			<label class="label mt-1 cursor-pointer items-start justify-start gap-3">
				<input
					type="checkbox"
					class="checkbox checkbox-primary mt-0.5"
					bind:checked={takeUploads}
				/>
				<span class="whitespace-normal text-sm">
					{$t('adventures.leave_take_uploads', { values: { count: myUploads, kind } })}
					<span class="block text-xs text-base-content/70">
						{takeUploads
							? $t('adventures.leave_take_uploads_on')
							: $t('adventures.leave_take_uploads_off')}
					</span>
				</span>
			</label>
		{/if}

		{#if othersUploads > 0}
			<div role="alert" class="alert alert-warning alert-soft mt-3 text-sm">
				{$t('adventures.leave_others_uploads', { values: { count: othersUploads } })}
			</div>
		{/if}

		<div class="modal-action">
			<form method="dialog">
				<button class="btn btn-outline" disabled={busy}>{$t('adventures.cancel')}</button>
			</form>
			<button class="btn btn-warning" disabled={busy || previewState !== 'ready'} onclick={leave}>
				{$t('adventures.leave')}
			</button>
		</div>
	</div>
	<form method="dialog" class="modal-backdrop"><button>close</button></form>
</dialog>
