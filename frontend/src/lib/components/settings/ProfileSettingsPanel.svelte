<script lang="ts">
	import { beforeNavigate, goto } from '$app/navigation';
	import { t } from 'svelte-i18n';
	import type { ProfileVisibility, User } from '#lib/types.js';
	import type { PrivacyPreview } from '#lib/traveler-impact.js';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import UserAvatar from '#lib/components/UserAvatar.svelte';
	import SettingsCard from './SettingsCard.svelte';
	import Account from '~icons/mdi/account';
	import Camera from '~icons/mdi/camera-outline';
	import Eye from '~icons/mdi/eye-outline';

	interface Props {
		user: User;
		/** Saves the name, username and photo; false when that failed. */
		onSaveDetails: (details: FormData) => Promise<boolean>;
		/** Saves at once, or asks first when going private would end shared trips. */
		onProfileVisibilityChange: (next: ProfileVisibility) => void;
		/** What going private would do to shared trips, when the server has said. */
		privacyPreview?: PrivacyPreview | null;
		/** False when the server is for signed-in users only (`ALLOW_PUBLIC_ACCESS`). */
		allowPublicAccess?: boolean;
	}

	let {
		user,
		onSaveDetails,
		onProfileVisibilityChange,
		privacyPreview = null,
		allowPublicAccess = true
	}: Props = $props();

	const FIELDS = ['username', 'first_name', 'last_name'] as const;
	const saved = () => ({
		username: user.username,
		first_name: user.first_name ?? '',
		last_name: user.last_name ?? ''
	});

	let typed = $state(saved());
	let photo = $state<File | null>(null);
	let photoUrl = $state<string | null>(null);
	let saving = $state(false);

	const changed = $derived(FIELDS.filter((field) => typed[field] !== saved()[field]));
	const dirty = $derived(changed.length > 0 || photo !== null);

	function choosePhoto(file: File | null) {
		if (photoUrl) URL.revokeObjectURL(photoUrl);
		photo = file;
		photoUrl = file ? URL.createObjectURL(file) : null;
	}

	function reset() {
		typed = saved();
		choosePhoto(null);
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (saving || !dirty) return;
		const details = new FormData();
		for (const field of changed) details.append(field, typed[field]);
		if (photo) details.append('profile_pic', photo);
		saving = true;
		if (await onSaveDetails(details)) reset();
		saving = false;
	}

	// Leaving with something unsaved asks first; closing the tab gets the browser's own question.
	let askingLeave = $state(false);
	let leavingTo: URL | null = null;
	beforeNavigate(({ cancel, to, type }) => {
		if (!dirty) return;
		cancel();
		if (type === 'leave') return;
		leavingTo = to?.url ?? null;
		askingLeave = true;
	});

	async function discard() {
		reset();
		if (leavingTo) await goto(leavingTo);
	}

	// Who can see the profile, narrowest first (#1226).
	const visibilities: { value: ProfileVisibility; label: string; hint: string }[] = [
		{
			value: 'private',
			label: 'settings.profile_visibility_private',
			hint: 'settings.profile_visibility_private_hint'
		},
		{
			value: 'signed_in',
			label: 'settings.profile_visibility_signed_in',
			hint: 'settings.profile_visibility_signed_in_hint'
		},
		{
			value: 'public',
			label: 'settings.profile_visibility_public',
			hint: 'settings.profile_visibility_public_hint'
		}
	];

	function chooseVisibility(event: Event & { currentTarget: HTMLInputElement }) {
		const chosen = event.currentTarget.value as ProfileVisibility;
		// The dots follow what is saved, not the click: the change may wait on a question.
		const saved = event.currentTarget
			.closest('fieldset')
			?.querySelector<HTMLInputElement>(`input[value="${user.profile_visibility}"]`);
		if (saved) saved.checked = true;
		onProfileVisibilityChange(chosen);
	}
</script>

{#if askingLeave}
	<DeleteWarning
		is_warning
		title={$t('adventures.discard_changes_title')}
		button_text={$t('adventures.discard')}
		description={$t('adventures.discard_unsaved_body')}
		on:close={() => (askingLeave = false)}
		on:confirm={discard}
	/>
{/if}

<div class="space-y-4 sm:space-y-6">
	<SettingsCard icon={Account} title={$t('settings.personal_info')}>
		<form class="space-y-4" onsubmit={save}>
			<div class="flex items-center gap-4">
				<UserAvatar
					{user}
					profilePic={photoUrl ?? user.profile_pic}
					className="h-20 w-20 shrink-0 rounded-full"
					textClass="text-2xl"
				/>
				<div class="min-w-0">
					<label class="btn btn-outline btn-sm focus-within:outline-2">
						<Camera class="h-4 w-4" />
						{$t('settings.choose_photo')}
						<input
							type="file"
							class="sr-only"
							accept="image/*"
							onchange={(e) => {
								const file = e.currentTarget.files?.[0];
								if (file) choosePhoto(file);
								// The same file can be chosen again after a cancel.
								e.currentTarget.value = '';
							}}
						/>
					</label>
					{#if photo}<p class="field-hint truncate">{photo.name}</p>{/if}
				</div>
			</div>
			<div class="grid grid-cols-1 gap-4 md:grid-cols-2">
				<div class="md:col-span-2">
					<label class="field-label" for="settings-username">{$t('auth.username')}</label>
					<input
						id="settings-username"
						type="text"
						class="input w-full"
						autocomplete="username"
						required
						bind:value={typed.username}
					/>
				</div>
				<div>
					<label class="field-label" for="settings-first-name">{$t('auth.first_name')}</label>
					<input
						id="settings-first-name"
						type="text"
						class="input w-full"
						autocomplete="given-name"
						bind:value={typed.first_name}
					/>
				</div>
				<div>
					<label class="field-label" for="settings-last-name">{$t('auth.last_name')}</label>
					<input
						id="settings-last-name"
						type="text"
						class="input w-full"
						autocomplete="family-name"
						bind:value={typed.last_name}
					/>
				</div>
			</div>
			{#if dirty}
				<div
					class="sticky bottom-3 z-10 flex flex-wrap items-center justify-end gap-2 rounded-box border border-primary/40 bg-base-100 p-3 shadow-lg"
				>
					<p class="me-auto text-sm font-medium" role="status">{$t('settings.unsaved_changes')}</p>
					<button type="button" class="btn btn-outline" disabled={saving} onclick={reset}>
						{$t('adventures.cancel')}
					</button>
					<button type="submit" class="btn btn-primary" disabled={saving}>
						{#if saving}<span class="loading loading-sm loading-spinner"></span>{/if}
						{$t('settings.save_changes')}
					</button>
				</div>
			{/if}
		</form>
	</SettingsCard>

	<SettingsCard
		icon={Eye}
		title={$t('settings.profile_visibility')}
		description={$t('settings.profile_visibility_desc')}
	>
		<fieldset>
			<legend class="sr-only">{$t('settings.profile_visibility')}</legend>
			<div class="grid gap-2 sm:grid-cols-3">
				{#each visibilities as option (option.value)}
					{@const unavailable = option.value === 'public' && !allowPublicAccess}
					<label
						class={[
							'flex gap-3 rounded-lg border p-3',
							user.profile_visibility === option.value
								? 'border-primary bg-primary/10'
								: 'border-base-300',
							unavailable ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'
						]}
					>
						<input
							type="radio"
							name="profile_visibility"
							class="radio mt-0.5 radio-sm radio-primary"
							value={option.value}
							checked={user.profile_visibility === option.value}
							disabled={unavailable}
							onchange={chooseVisibility}
						/>
						<span class="min-w-0">
							<span class="block text-sm font-semibold">{$t(option.label)}</span>
							<span class="block text-sm text-base-content/70">
								{unavailable ? $t('settings.profile_visibility_public_off') : $t(option.hint)}
							</span>
						</span>
					</label>
				{/each}
			</div>
		</fieldset>
		{#if user.profile_visibility !== 'private'}
			<div class="mt-3 space-y-2 text-sm text-caution empty:hidden">
				{#if (user.shared_collection_count ?? 0) > 0}
					<p>
						{$t('settings.public_profile_sharing_warning', {
							values: { count: user.shared_collection_count ?? 0 }
						})}
					</p>
				{/if}
				{#if (privacyPreview?.copies ?? 0) > 0}
					<p>
						{$t('traveler_impact.privacy_copies', {
							values: { count: privacyPreview?.copies ?? 0 }
						})}
						{$t('traveler_impact.others_keep_visits')}
					</p>
				{/if}
				{#if (user.pending_collection_invite_count ?? 0) > 0}
					<p>
						{$t('settings.public_profile_invite_warning', {
							values: { count: user.pending_collection_invite_count ?? 0 }
						})}
					</p>
				{/if}
			</div>
		{/if}
	</SettingsCard>
</div>
