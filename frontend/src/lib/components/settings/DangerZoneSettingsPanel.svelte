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
	import DeleteIcon from '~icons/mdi/delete-outline';

	interface Props {
		user: User;
		/** Shows what deleting does and the form, without the button that leads there. */
		open?: boolean;
		/** What deleting would do to shared trips, when the server has said. */
		deletionPreview?: DeletionPreview | null;
	}

	let { user, open = $bindable(false), deletionPreview = null }: Props = $props();

	let password = $state('');
	let isDeleting = $state(false);
	const asksPassword = $derived(user.has_password && !user.disable_password);

	let accountDeletionBlocked = $derived(user.is_staff);

	let deleteForm: HTMLFormElement | undefined = $state();
	let askingDelete = $state(false);
	// Set once the dialog is confirmed, so the resubmit goes through instead of reopening it.
	let deleteApproved = false;

	function submitApprovedDelete() {
		deleteApproved = true;
		deleteForm?.requestSubmit();
	}
</script>

<SettingsCard
	id="danger"
	icon={DeleteIcon}
	tone="error"
	title={$t('settings.delete_account_title')}
	description={$t(
		accountDeletionBlocked
			? 'settings.delete_account_staff_blocked'
			: 'settings.delete_account_desc'
	)}
>
	{#if accountDeletionBlocked}
		<p class="text-sm">{$t('settings.delete_account_staff_blocked_desc')}</p>
	{:else if !open}
		<button type="button" class="btn btn-outline btn-error" onclick={() => (open = true)}>
			{$t('settings.delete_account')}
		</button>
	{:else}
		<div class="mb-4 alert alert-soft text-sm alert-error">
			<ul class="list-disc space-y-1 pl-4">
				<li>{$t('settings.delete_account_warning')}</li>
				<li>{$t('settings.delete_account_travelers_keep')}</li>
				<li>{$t('settings.delete_account_stripe_warning')}</li>
			</ul>
		</div>
		{#if deletionPreview}
			<div class="rounded-lg border border-base-300 bg-base-200/60 p-4 mb-4 space-y-2 text-sm">
				<p class="font-semibold">{$t('traveler_impact.account_title')}</p>
				<p>
					{$t('traveler_impact.account_deleted', {
						values: {
							locations: deletionPreview.locations,
							collections: deletionPreview.collections
						}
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

		<form
			bind:this={deleteForm}
			method="POST"
			action="?/deleteAccount"
			use:enhance={({ cancel }) => {
				if (!deleteApproved) {
					cancel();
					askingDelete = true;
					return;
				}
				deleteApproved = false;
				isDeleting = true;
				return async ({ result, update }) => {
					if (result.type === 'redirect') {
						// The account is gone and its session with it: say so, then leave for the login page.
						addToast('success', $t('settings.delete_account_done'));
						await goto('/login', { invalidateAll: true });
					} else {
						await update();
					}
					isDeleting = false;
				};
			}}
			class="space-y-4 max-w-md"
		>
			<input type="hidden" name="confirmation" value={user.username} />

			{#if asksPassword}
				<div class="flex flex-col">
					<label class="field-label" for="delete-password"
						>{$t('settings.delete_account_enter_password')}</label
					>
					<input
						id="delete-password"
						name="password"
						type="password"
						bind:value={password}
						class="input w-full"
						autocomplete="current-password"
						required
					/>
				</div>
			{/if}

			{#if page.form?.deleteAccountError}
				<div class="alert alert-soft py-2 text-sm alert-error">
					<span>{$t(page.form.deleteAccountError)}</span>
				</div>
			{/if}

			<button
				type="submit"
				class="btn btn-error"
				disabled={isDeleting || (asksPassword && !password)}
			>
				{#if isDeleting}<span class="loading loading-sm loading-spinner"></span>{/if}
				{$t('settings.delete_account')}
			</button>
		</form>
	{/if}
</SettingsCard>

{#if askingDelete}
	<DeleteWarning
		title={$t('settings.delete_account')}
		button_text={$t('settings.delete_account')}
		description={$t('settings.delete_account_confirm_prompt')}
		is_delete={true}
		confirm_text={user.username}
		confirm_label={$t('settings.delete_account_confirmation_label')}
		on:close={() => (askingDelete = false)}
		on:confirm={submitApprovedDelete}
	/>
{/if}
