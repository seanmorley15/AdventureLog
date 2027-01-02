<script lang="ts">
	import { t } from 'svelte-i18n';
	import SettingsCard from './SettingsCard.svelte';
	import Email from '~icons/mdi/email-outline';
	import Plus from '~icons/mdi/plus';

	type Address = { email: string; verified?: boolean; primary?: boolean };

	interface Props {
		emails: Address[];
		newEmail: string;
		onVerify: (email: Address) => void;
		onMakePrimary: (email: Address) => void;
		onRemove: (email: Address) => void;
		onAdd: () => void;
	}

	let {
		emails,
		newEmail = $bindable(),
		onVerify,
		onMakePrimary,
		onRemove,
		onAdd
	}: Props = $props();
</script>

<SettingsCard
	id="emails"
	icon={Email}
	title={$t('settings.email_addresses')}
	description={$t('settings.email_addresses_desc')}
>
	{#if emails.length > 0}
		<ul class="divide-y divide-base-300">
			{#each emails as email (email.email)}
				<li class="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 first:pt-0">
					<div class="min-w-0 max-sm:w-full sm:flex-1">
						<p class="font-medium break-all">{email.email}</p>
						<div class="mt-1 flex flex-wrap gap-2">
							{#if email.primary}
								<span class="badge badge-sm badge-primary">{$t('settings.primary')}</span>
							{/if}
							<span class="badge badge-sm {email.verified ? 'badge-success' : 'badge-warning'}">
								{$t(email.verified ? 'settings.verified' : 'settings.not_verified')}
							</span>
						</div>
					</div>
					{#if !email.verified}
						<button type="button" class="btn btn-outline btn-sm" onclick={() => onVerify(email)}>
							{$t('settings.verify')}
						</button>
					{:else if !email.primary}
						<button
							type="button"
							class="btn btn-outline btn-sm"
							onclick={() => onMakePrimary(email)}
						>
							{$t('settings.make_primary')}
						</button>
					{/if}
					{#if emails.length > 1 && !email.primary}
						<button type="button" class="btn btn-outline btn-sm" onclick={() => onRemove(email)}>
							{$t('adventures.remove')}
						</button>
					{/if}
				</li>
			{/each}
		</ul>
	{:else}
		<p class="text-base-content/70">{$t('settings.no_email_set')}</p>
	{/if}

	<form
		class="mt-4 max-w-xl"
		onsubmit={(e) => {
			e.preventDefault();
			onAdd();
		}}
	>
		<label class="field-label" for="settings-new-email">
			{$t('settings.add_new_email_address')}
		</label>
		<div class="flex flex-col gap-2 sm:flex-row sm:items-center">
			<input
				id="settings-new-email"
				type="email"
				bind:value={newEmail}
				class="input w-full sm:flex-1"
				placeholder="name@example.com"
				required
			/>
			<button class="btn btn-primary"><Plus class="h-5 w-5" />{$t('settings.add_email')}</button>
		</div>
	</form>
</SettingsCard>
