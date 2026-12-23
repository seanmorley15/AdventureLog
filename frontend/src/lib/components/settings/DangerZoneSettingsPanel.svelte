<script lang="ts">
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { addToast } from '#lib/toasts.js';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import type { User } from '#lib/types.js';
	import type { DeletionPreview } from '#lib/traveler-impact.js';
	import TravelerImpact from '#lib/components/collections/TravelerImpact.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import SettingsCard from './SettingsCard.svelte';
	import SettingsSectionHeader from './SettingsSectionHeader.svelte';

	interface Props {
		user: User;
		deleteConfirmation: string;
		deletePassword: string;
		isDeletingAccount: boolean;
		canDeleteAccount: boolean;
		/** What deleting would do to shared trips, when the server has said. */
		deletionPreview?: DeletionPreview | null;
	}

	let {
		user,
		deleteConfirmation = $bindable(),
		deletePassword = $bindable(),
		isDeletingAccount = $bindable(),
		canDeleteAccount,
		deletionPreview = null
	}: Props = $props();

	let accountDeletionBlocked = $derived(user.is_staff);

	let deleteForm: HTMLFormElement | undefined = $state();
	let askingDelete = $state(false);
	// Set once the dialog is confirmed, so the resubmit goes through instead of reopening it.
	let deleteApproved = false;

	function submitApprovedDelete() {
		deleteConfirmation = user.username;
		deleteApproved = true;
		deleteForm?.requestSubmit();
	}
</script>

<SettingsCard className="border border-error/30">
	<SettingsSectionHeader
		icon="⚠️"
		iconBgClass="bg-error/10"
		title={$t('settings.danger_zone')}
		description={$t('settings.danger_zone_desc')}
	/>

	{#if accountDeletionBlocked}
		<div class="alert alert-warning mb-6">
			<div>
				<p class="font-semibold">{$t('settings.delete_account_staff_blocked')}</p>
				<p class="text-sm mt-1">{$t('settings.delete_account_staff_blocked_desc')}</p>
			</div>
		</div>
	{:else}
		<div class="alert alert-error mb-6">
			<div>
				<p class="font-semibold">{$t('settings.delete_account_title')}</p>
				<p class="text-sm mt-1">{$t('settings.delete_account_warning')}</p>
				<p class="text-sm mt-1">{$t('settings.delete_account_travelers_keep')}</p>
				<p class="text-sm mt-1">{$t('settings.delete_account_stripe_warning')}</p>
			</div>
		</div>
	{/if}

	{#if !accountDeletionBlocked && deletionPreview}
		<div class="rounded-lg border border-base-300 bg-base-200/60 p-4 mb-6 space-y-2 text-sm">
			<p class="font-semibold">{$t('traveler_impact.account_title')}</p>
			<p>
				{$t('traveler_impact.account_deleted', {
					values: { locations: deletionPreview.locations, collections: deletionPreview.collections }
				})}
			</p>
			{#if deletionPreview.shared_collections_left > 0}
				<p>
					{$t('traveler_impact.account_left', {
						values: { count: deletionPreview.shared_collections_left }
					})}
				</p>
			{/if}
			{#if deletionPreview.collection_copies > 0}
				<p>
					{$t('traveler_impact.account_collection_copies', {
						values: { count: deletionPreview.collection_copies }
					})}
				</p>
			{/if}
			{#if deletionPreview.visits_detached > 0}
				<p>
					{$t('traveler_impact.account_detached', {
						values: { count: deletionPreview.visits_detached }
					})}
				</p>
			{/if}
			{#if deletionPreview.visits_deleted > 0}
				<p>
					{$t('traveler_impact.account_visits_deleted', {
						values: { count: deletionPreview.visits_deleted }
					})}
				</p>
			{/if}
			{#if deletionPreview.others_uploads > 0}
				<p>
					{$t('traveler_impact.others_uploads', {
						values: { count: deletionPreview.others_uploads }
					})}
				</p>
			{/if}
			<TravelerImpact
				people={deletionPreview.people_released}
				places={deletionPreview.places_copied}
				othersKeep={false}
			/>
		</div>
	{/if}

	{#if !accountDeletionBlocked}
		<p class="text-sm text-base-content/80 mb-6">{$t('settings.danger_zone_instructions')}</p>
	{/if}

	<form
		bind:this={deleteForm}
		method="POST"
		action="?/deleteAccount"
		use:enhance={({ cancel }) => {
			if (accountDeletionBlocked || !deleteApproved) {
				cancel();
				if (!accountDeletionBlocked) askingDelete = true;
				return;
			}
			deleteApproved = false;
			isDeletingAccount = true;
			return async ({ result, update }) => {
				if (result.type === 'redirect') {
					// The account is gone and its session with it: say so, then leave for the login page.
					addToast('success', $t('settings.delete_account_done'));
					await goto('/login', { invalidateAll: true });
				} else {
					await update();
				}
				isDeletingAccount = false;
			};
		}}
		class="space-y-4 max-w-md"
	>
		<fieldset
			disabled={accountDeletionBlocked}
			class={['space-y-4', accountDeletionBlocked && 'opacity-50 cursor-not-allowed']}
		>
			<input type="hidden" name="confirmation" value={deleteConfirmation} />

			{#if user.has_password && !user.disable_password}
				<div class="flex flex-col">
					<label class="field-label" for="delete-password"
						>{$t('settings.delete_account_password_label')}</label
					>
					<input
						id="delete-password"
						name="password"
						type="password"
						bind:value={deletePassword}
						class="input input-error w-full"
						autocomplete="current-password"
						required
					/>
				</div>
			{/if}

			{#if page.form?.deleteAccountError}
				<div class="alert alert-error py-2 text-sm">
					<span>{$t(page.form.deleteAccountError)}</span>
				</div>
			{/if}

			<button
				type="submit"
				class="btn btn-error"
				disabled={accountDeletionBlocked || !canDeleteAccount || isDeletingAccount}
			>
				{#if isDeletingAccount}
					<span class="loading loading-spinner loading-sm mr-2"></span>
				{/if}
				{$t('settings.delete_account')}
			</button>
		</fieldset>
	</form>
</SettingsCard>

{#if askingDelete}
	<DeleteWarning
		title={$t('settings.delete_account')}
		button_text={$t('settings.delete_account')}
		description={$t('settings.delete_account_confirm_prompt')}
		is_warning={true}
		confirm_text={user.username}
		confirm_label={$t('settings.delete_account_confirmation_label')}
		on:close={() => (askingDelete = false)}
		on:confirm={submitApprovedDelete}
	/>
{/if}
