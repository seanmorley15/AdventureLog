<script lang="ts">
	import { enhance } from '$app/forms';
	import { t } from 'svelte-i18n';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { jobErrorMessage, waitForJob } from '#lib/jobs.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import Upload from '~icons/mdi/upload';

	interface Props {
		onClose: () => void;
		onImported: () => void;
	}

	let { onClose, onImported }: Props = $props();

	const uid = $props.id();
	let files: FileList | undefined = $state();
	let linkExisting = $state(true);
	let importing = $state(false);
	let error = $state('');
</script>

<AppDialog
	title={$t('adventures.import_collection')}
	subtitle={$t('adventures.import_collection_hint')}
	icon={Upload}
	busy={importing}
	{onClose}
>
	<form
		id="{uid}-form"
		method="POST"
		action="?/restoreData"
		enctype="multipart/form-data"
		class="space-y-4"
		use:enhance={() => {
			importing = true;
			error = '';
			return async ({ result }) => {
				// The import runs in a background job: the dialog stays until it finishes.
				try {
					if (result.type === 'success') {
						if (result.data?.jobId) await waitForJob(result.data.jobId as string);
						onImported();
						return;
					}
					error = apiErrorMessage(
						result.type === 'failure' ? result.data?.details : null,
						$t('adventures.import_failed')
					);
				} catch (e) {
					error = jobErrorMessage(e, $t('adventures.import_failed'));
				} finally {
					importing = false;
				}
			};
		}}
	>
		<div>
			<label class="field-label" for="{uid}-file">{$t('adventures.import_file_label')}</label>
			<input
				id="{uid}-file"
				type="file"
				name="file"
				accept=".zip"
				required
				class="file-input w-full"
				bind:files
			/>
		</div>
		<input type="hidden" name="existing_locations" value={linkExisting ? 'link' : 'create'} />
		<label class="filter-option items-start">
			<input type="checkbox" class="checkbox checkbox-primary" bind:checked={linkExisting} />
			<span class="min-w-0">
				<span class="block text-sm font-semibold">{$t('adventures.import_link_existing')}</span>
				<span class="field-hint block">{$t('adventures.import_link_existing_help')}</span>
			</span>
		</label>
		{#if error}<div role="alert" class="alert alert-error alert-soft text-sm">{error}</div>{/if}
	</form>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" disabled={importing} onclick={close}>
			{$t('adventures.cancel')}
		</button>
		<button
			type="submit"
			form="{uid}-form"
			class="btn btn-primary"
			disabled={importing || !files?.length}
		>
			{#if importing}<span class="loading loading-spinner loading-sm"></span>{/if}
			{$t(importing ? 'adventures.importing' : 'adventures.import')}
		</button>
	{/snippet}
</AppDialog>
