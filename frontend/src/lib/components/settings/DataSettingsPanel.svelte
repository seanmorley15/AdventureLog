<script lang="ts">
	import { enhance } from '$app/forms';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import { jobErrorMessage, runExport } from '#lib/jobs.js';
	import type { MediaUsage } from '#lib/types.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import RecentExports from './RecentExports.svelte';
	import SettingsCard from './SettingsCard.svelte';
	import AccountIcon from '~icons/mdi/account-circle-outline';
	import Alert from '~icons/mdi/alert';
	import Backup from '~icons/mdi/download-outline';
	import Check from '~icons/mdi/check';
	import Close from '~icons/mdi/close';
	import Database from '~icons/mdi/database-outline';
	import Image from '~icons/mdi/image-outline';
	import MapCheck from '~icons/mdi/map-check-outline';
	import Paperclip from '~icons/mdi/paperclip';
	import Restore from '~icons/mdi/backup-restore';
	import Run from '~icons/mdi/run';

	interface Props {
		mediaUsage: MediaUsage;
		isRestoring: boolean;
		/** The server took the file: a job to follow, or null when it is already done. */
		onRestoreAccepted: (jobId: string | null) => void;
		onUpdateRegions: () => Promise<void>;
	}

	let {
		mediaUsage,
		isRestoring = $bindable(),
		onRestoreAccepted,
		onUpdateRegions
	}: Props = $props();

	const total = $derived(mediaUsage.total_bytes ?? 0);
	const limit = $derived(mediaUsage.limit_bytes ?? null);
	const percent = $derived(limit ? Math.min(100, Math.round((total / limit) * 100)) : 0);
	const parts = $derived([
		{ icon: Image, label: $t('adventures.images'), bytes: mediaUsage.images_bytes },
		{ icon: Paperclip, label: $t('adventures.attachments'), bytes: mediaUsage.attachments_bytes },
		{ icon: Run, label: $t('settings.activities'), bytes: mediaUsage.activities_bytes },
		{ icon: AccountIcon, label: $t('auth.profile_picture'), bytes: mediaUsage.profile_pics_bytes }
	]);

	const inBackup = $derived([
		$t('locations.locations'),
		$t('adventures.visits'),
		$t('navbar.collections'),
		$t('settings.media')
	]);
	const notInBackup = $derived([
		$t('settings.collections_shared_with_you'),
		$t('navbar.settings'),
		$t('navbar.profile'),
		$t('settings.integrations_settings')
	]);

	function formatBytes(bytes: number) {
		if (!bytes || bytes <= 0) return '0 B';
		const units = ['B', 'KB', 'MB', 'GB', 'TB'];
		const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
		const value = bytes / Math.pow(1024, index);
		return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
	}

	// The backup is built on the server in the background; the file downloads when it is ready.
	let isPreparingBackup = $state(false);
	async function downloadBackup() {
		if (isPreparingBackup) return;
		isPreparingBackup = true;
		addToast('info', $t('jobs.preparing'));
		try {
			await runExport('/api/backup/export/');
		} catch (e) {
			addToast('error', jobErrorMessage(e, $t('jobs.failed')));
		} finally {
			isPreparingBackup = false;
		}
	}

	let isUpdatingRegions = $state(false);
	async function updateRegions() {
		isUpdatingRegions = true;
		await onUpdateRegions();
		isUpdatingRegions = false;
	}

	let restoreForm: HTMLFormElement | undefined = $state();
	let hasFile = $state(false);
	let askingRestore = $state(false);
	// Set once the dialog is confirmed, so the resubmit goes through instead of reopening it.
	let restoreApproved = false;

	function confirmRestore() {
		askingRestore = false;
		restoreApproved = true;
		restoreForm?.requestSubmit();
	}
</script>

{#if askingRestore}
	<AppDialog
		size="sm"
		icon={Alert}
		tone="warning"
		title={$t('settings.restore_confirm_title')}
		onClose={() => (askingRestore = false)}
	>
		<ul class="list-disc space-y-2 ps-5 text-base-content/70">
			<li>{$t('settings.restore_confirm_replaces')}</li>
			<li>{$t('settings.restore_confirm_members')}</li>
			<li>{$t('settings.restore_confirm_shared')}</li>
		</ul>
		{#snippet footer({ close })}
			<button type="button" class="btn btn-outline" onclick={close}>
				{$t('adventures.cancel')}
			</button>
			<button type="button" class="btn btn-error" onclick={confirmRestore}>
				{$t('settings.restore_confirm')}
			</button>
		{/snippet}
	</AppDialog>
{/if}

<div class="space-y-4 sm:space-y-6">
	<SettingsCard
		icon={Backup}
		title={$t('settings.backup_your_data')}
		description={$t('settings.backup_your_data_desc')}
	>
		<div class="mb-4 grid gap-4 text-sm sm:grid-cols-2">
			<div>
				<h3 class="mb-1 font-semibold">{$t('settings.whats_included')}</h3>
				<ul class="space-y-1">
					{#each inBackup as item (item)}
						<li class="flex items-center gap-2">
							<Check class="h-4 w-4 shrink-0 text-success" />{item}
						</li>
					{/each}
				</ul>
			</div>
			<div>
				<h3 class="mb-1 font-semibold">{$t('settings.not_included')}</h3>
				<ul class="space-y-1 text-base-content/70">
					{#each notInBackup as item (item)}
						<li class="flex items-center gap-2"><Close class="h-4 w-4 shrink-0" />{item}</li>
					{/each}
				</ul>
			</div>
		</div>
		<button
			type="button"
			class="btn btn-primary"
			onclick={downloadBackup}
			disabled={isPreparingBackup}
		>
			{#if isPreparingBackup}<span class="loading loading-sm loading-spinner"></span>
			{:else}<Backup class="h-5 w-5" />{/if}
			{$t('settings.download_backup')}
		</button>
		<RecentExports />
	</SettingsCard>

	<SettingsCard
		icon={Restore}
		title={$t('settings.restore_data')}
		description={$t('settings.restore_replaces_hint')}
	>
		<form
			bind:this={restoreForm}
			method="post"
			action="?/restoreData"
			enctype="multipart/form-data"
			class="max-w-xl space-y-3"
			use:enhance={({ cancel }) => {
				if (!restoreApproved) {
					cancel();
					askingRestore = true;
					return;
				}
				restoreApproved = false;
				isRestoring = true;
				return async ({ result, update }) => {
					await update({ reset: false, invalidateAll: false });
					if (result.type === 'success') {
						onRestoreAccepted((result.data?.restoreJobId as string | undefined) ?? null);
					} else isRestoring = false;
				};
			}}
		>
			<input type="hidden" name="confirm" value="yes" />
			<input
				type="file"
				name="file"
				class="file-input w-full"
				aria-label={$t('settings.select_backup_file')}
				accept=".zip"
				required
				disabled={isRestoring}
				onchange={(e) => (hasFile = !!e.currentTarget.files?.length)}
			/>
			{#if page.form?.message}
				<div class="alert alert-soft py-2 text-sm alert-error" role="alert">
					<span>{$t(page.form.message, { values: page.form.values ?? {} })}</span>
				</div>
			{/if}
			<button type="submit" class="btn btn-outline" disabled={!hasFile || isRestoring}>
				{#if isRestoring}<span class="loading loading-sm loading-spinner"></span>
				{:else}<Restore class="h-5 w-5" />{/if}
				{$t('settings.restore_data')}
			</button>
		</form>
	</SettingsCard>

	<SettingsCard
		icon={Database}
		title={$t('settings.media_storage')}
		description={limit
			? $t('settings.media_usage_summary', {
					values: { used: formatBytes(total), limit: formatBytes(limit), percent }
				})
			: $t('settings.media_usage_unlimited', { values: { used: formatBytes(total) } })}
	>
		{#if limit}
			<progress
				class="progress mb-4 w-full progress-primary"
				value={percent}
				max="100"
				aria-label={$t('settings.media_storage')}
			></progress>
		{/if}
		<ul class="grid gap-3 sm:grid-cols-3">
			{#each parts as part (part.label)}
				<li class="flex items-center gap-3 rounded-xl bg-base-200 p-3">
					<part.icon class="h-6 w-6 shrink-0 text-primary" />
					<div class="min-w-0">
						<p class="text-lg leading-tight font-bold">{formatBytes(part.bytes)}</p>
						<p class="text-sm text-base-content/70">{part.label}</p>
					</div>
				</li>
			{/each}
		</ul>
	</SettingsCard>

	<SettingsCard
		icon={MapCheck}
		title={$t('settings.region_updates')}
		description={$t('settings.region_updates_desc')}
	>
		<button
			type="button"
			class="btn btn-outline"
			onclick={updateRegions}
			disabled={isUpdatingRegions}
		>
			{#if isUpdatingRegions}<span class="loading loading-sm loading-spinner"></span>{/if}
			{$t('adventures.update_visited_regions')}
		</button>
	</SettingsCard>
</div>
