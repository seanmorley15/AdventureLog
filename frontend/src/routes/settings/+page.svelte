<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto, invalidate, invalidateAll } from '$app/navigation';
	import { t } from 'svelte-i18n';
	import { sanitizeBasemapType } from '#lib';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { jobErrorMessage, waitForJob } from '#lib/jobs.js';
	import { isReauthRequired, reauthenticateWithPassword } from '#lib/reauthenticate.js';
	import { sectionForTab, settingsSections } from '#lib/settings-sections.js';
	import { addToast } from '#lib/toasts.js';
	import { translateCode } from '#lib/translate-code.js';
	import type { DeletionPreview, PrivacyPreview } from '#lib/traveler-impact.js';
	import type { APIKey, MediaUsage, ProfileVisibility, User } from '#lib/types.js';
	import AboutModal from '#lib/components/AboutModal.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import TotpModal from '#lib/components/TOTPModal.svelte';
	import AdminSettingsPanel from '#lib/components/settings/AdminSettingsPanel.svelte';
	import DangerZoneSettingsPanel from '#lib/components/settings/DangerZoneSettingsPanel.svelte';
	import DataSettingsPanel from '#lib/components/settings/DataSettingsPanel.svelte';
	import EmailsSettingsPanel from '#lib/components/settings/EmailsSettingsPanel.svelte';
	import IntegrationsSettings from '#lib/components/settings/IntegrationsSettings.svelte';
	import PreferencesSettingsPanel from '#lib/components/settings/PreferencesSettingsPanel.svelte';
	import ProfileSettingsPanel from '#lib/components/settings/ProfileSettingsPanel.svelte';
	import SecuritySettingsPanel from '#lib/components/settings/SecuritySettingsPanel.svelte';
	import SettingsNav from '#lib/components/settings/SettingsNav.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import Cog from '~icons/mdi/cog';

	let { data } = $props();

	// What the server last said; a change made here replaces it until the server says something new.
	const loaded = $derived(data.props);
	const account = $derived(data.user as User);
	let user = $derived<User>({ ...account, map_style: sanitizeBasemapType(account.map_style) });
	let emails = $derived(loaded.emails);
	let immichIntegration = $derived(loaded.immichIntegration);
	let stravaUserEnabled = $derived(loaded.stravaUserEnabled);
	let wandererEnabled = $derived(loaded.wandererEnabled);
	let wandererIntegration = $derived(loaded.wandererIntegration);
	let endurainEnabled = $derived(loaded.endurainEnabled);
	let endurainIntegration = $derived(loaded.endurainIntegration);
	let apiKeys = $derived(loaded.apiKeys);
	let sessions = $derived(loaded.sessions);
	let mfaEnabled = $derived(loaded.authenticators);
	const mediaUsage = $derived(
		loaded.mediaUsage ??
			({
				total_bytes: 0,
				limit_bytes: null,
				images_bytes: 0,
				attachments_bytes: 0,
				activities_bytes: 0,
				profile_pics_bytes: 0,
				images_files: 0,
				attachments_files: 0,
				activities_files: 0,
				profile_pics_files: 0
			} as MediaUsage)
	);

	const tab = $derived(page.url.searchParams.get('tab'));
	/** Null on `/settings` itself: phones show the list of sections, wide screens the first one. */
	const chosen = $derived(sectionForTab(tab, user.is_staff));
	const activeSection = $derived(chosen ?? 'profile');
	const sectionLabel = $derived(
		$t(settingsSections(user.is_staff).find((section) => section.id === activeSection)!.label)
	);

	let new_email = $state('');
	let newPassword = $state('');
	let confirmPassword = $state('');
	let isRestoring = $state(false);
	let isMFAModalOpen = $state(false);
	let mfaDisableNeedsReauth = $state(false);
	let mfaDisablePassword = $state('');
	let mfaDisableReauthError = $state(false);
	let isDisablingMfa = $state(false);
	let isVerifyingMfaDisablePassword = $state(false);
	let isRevokingSession = $state(false);
	let newApiKeyName = $state('');
	let newlyCreatedKey: string | null = $state(null);
	let keyCopied = $state(false);
	let aboutOpen = $state(false);

	// What going private would do (trips left, copies kept, what is deleted), asked of the server once.
	let privacyPreview = $state<PrivacyPreview | null>(null);
	// What deleting the account would do to shared trips, asked once that form opens.
	let deletionPreview = $state<DeletionPreview | null>(null);
	let deletionOpen = $state(false);
	const profileSharingImpact = $derived(
		(user.shared_collection_count ?? 0) + (user.pending_collection_invite_count ?? 0)
	);

	async function loadPreview<T>(url: string): Promise<T | null> {
		try {
			const res = await fetch(url);
			return res.ok ? ((await res.json()) as T) : null;
		} catch {
			return null;
		}
	}

	$effect(() => {
		if (deletionOpen && !deletionPreview) {
			loadPreview<DeletionPreview>('/api/account/deletion-preview/').then(
				(preview) => (deletionPreview = preview)
			);
		}
	});

	onMount(() => {
		if (profileSharingImpact > 0) {
			loadPreview<PrivacyPreview>('/api/account/privacy-preview/').then(
				(preview) => (privacyPreview = preview)
			);
		}
		// Links from before the sections were joined still end at what they name.
		if (tab === 'about' || tab === 'advanced') aboutOpen = true;
		if (tab === 'danger') deletionOpen = true;
		if (tab === 'danger' || tab === 'emails') document.getElementById(tab)?.scrollIntoView();
	});

	type SavedAccount = User & {
		left_shared_collections?: number;
		revoked_collection_invites?: number;
		kept_copies?: number;
	};

	/** The account as saved, or null after saying what went wrong. */
	async function patchAccount(body: FormData | Partial<User>): Promise<SavedAccount | null> {
		let answer: unknown = null;
		try {
			const res = await fetch('/api/account/', {
				method: 'PATCH',
				...(body instanceof FormData
					? { body }
					: { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
			});
			answer = await res.json().catch(() => null);
			if (res.ok) {
				// The rest of the app shows names, units and dates from the same account.
				void invalidate('app:user');
				return answer as SavedAccount;
			}
		} catch {
			// Said below.
		}
		addToast('error', apiErrorMessage(answer, $t('settings.update_error')));
		return null;
	}

	/** Shows the choice at once and saves it; the old one comes back when that fails. */
	async function saveNow(changes: Partial<User>) {
		const before = Object.fromEntries(
			Object.keys(changes).map((key) => [key, user[key as keyof User]])
		);
		user = { ...user, ...changes };
		const saved = await patchAccount(changes);
		if (saved) addToast('success', savedMessage(saved));
		else user = { ...user, ...before };
	}

	async function saveDetails(details: FormData): Promise<boolean> {
		const saved = await patchAccount(details);
		if (!saved) return false;
		user = { ...user, ...saved, map_style: user.map_style };
		addToast('success', $t('settings.saved'));
		return true;
	}

	/** The lines the privacy dialog shows under its question. */
	function privacyConfirmText(): string {
		const shared = privacyPreview?.left_shared_collections ?? user.shared_collection_count ?? 0;
		const invites =
			privacyPreview?.revoked_collection_invites ?? user.pending_collection_invite_count ?? 0;
		const lines: string[] = [];
		if (shared > 0) lines.push($t('traveler_impact.privacy_left', { values: { count: shared } }));
		const copies = privacyPreview?.copies ?? 0;
		if (copies > 0) lines.push($t('traveler_impact.privacy_copies', { values: { count: copies } }));
		const deleted = privacyPreview?.visits_deleted ?? 0;
		if (deleted > 0)
			lines.push($t('traveler_impact.privacy_visits_deleted', { values: { count: deleted } }));
		const uploads = privacyPreview?.others_uploads ?? 0;
		if (uploads > 0)
			lines.push($t('traveler_impact.others_uploads', { values: { count: uploads } }));
		if (shared > 0) lines.push($t('traveler_impact.others_keep_visits'));
		if (invites > 0)
			lines.push($t('traveler_impact.privacy_invites', { values: { count: invites } }));
		return lines.join('\n');
	}

	let pendingPrivate = $state(false);

	function changeProfileVisibility(next: ProfileVisibility) {
		if (next === 'private' && user.profile_visibility !== 'private' && profileSharingImpact > 0) {
			pendingPrivate = true;
		} else void saveNow({ profile_visibility: next });
	}

	function savedMessage(form: SavedAccount) {
		const messages: string[] = [$t('settings.saved')];
		if ((form.left_shared_collections ?? 0) > 0) {
			messages.push(
				$t('settings.public_profile_left_collections', {
					values: { count: form.left_shared_collections ?? 0 }
				})
			);
		}
		// What the server says it copied (what the release returned), not what the preview expected.
		if ((form.kept_copies ?? 0) > 0) {
			messages.push(
				$t('settings.public_profile_kept_copies', { values: { count: form.kept_copies ?? 0 } })
			);
		}
		if ((form.revoked_collection_invites ?? 0) > 0) {
			messages.push(
				$t('settings.public_profile_revoked_invites', {
					values: { count: form.revoked_collection_invites ?? 0 }
				})
			);
		}
		return messages.join(' ');
	}

	// A restore runs on the server in the background; stay on "restoring" until it has finished.
	async function followRestore(jobId: string | null) {
		try {
			if (jobId) {
				addToast('info', $t('jobs.restoring'));
				await waitForJob(jobId);
			}
			await invalidateAll();
			addToast('success', $t('settings.restore_done'));
		} catch (e) {
			addToast(
				'error',
				$t('settings.restore_error', { values: { detail: jobErrorMessage(e, '') } })
			);
		} finally {
			isRestoring = false;
		}
	}

	async function checkVisitedRegions() {
		const res = await fetch('/api/visited-regions/sync/', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' }
		});
		const result = await res.json();
		if (res.ok) {
			addToast(
				'success',
				`${result.new_regions} ${$t('adventures.regions_updated')}. ${result.new_cities} ${$t('adventures.cities_updated')}.`
			);
		} else {
			addToast('error', $t('adventures.error_updating_regions'));
		}
	}

	async function removeEmail(email: { email: string; verified?: boolean; primary?: boolean }) {
		const res = await fetch('/api/auth/browser/v1/account/email', {
			method: 'DELETE',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ email: email.email })
		});
		if (res.ok) {
			addToast('success', $t('settings.email_removed'));
			emails = emails.filter((e) => e.email !== email.email);
		} else {
			addToast('error', $t('settings.email_removed_error'));
		}
	}

	async function setPasswordDisabled(disabled: boolean) {
		user = { ...user, disable_password: disabled };
		const res = await fetch(`/api/account/password-login/${disabled ? 'disable' : 'enable'}/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' }
		}).catch(() => null);
		if (res?.ok) {
			addToast(
				'success',
				$t(disabled ? 'settings.password_disabled' : 'settings.password_enabled')
			);
			return;
		}
		user = { ...user, disable_password: !disabled };
		addToast(
			'error',
			$t(disabled ? 'settings.password_disabled_error' : 'settings.password_enabled_error')
		);
	}

	async function verifyEmail(email: { email: string; verified?: boolean; primary?: boolean }) {
		const res = await fetch('/api/auth/browser/v1/account/email', {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ email: email.email })
		});
		if (res.ok) addToast('success', $t('settings.verify_email_success'));
		else addToast('error', $t('settings.verify_email_error'));
	}

	async function addEmail() {
		const res = await fetch('/api/auth/browser/v1/account/email', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ email: new_email })
		});
		if (res.ok) {
			addToast('success', $t('settings.email_added'));
			emails = [...emails, { email: new_email, verified: false, primary: false }];
			new_email = '';
		} else {
			const error = await res.json().catch(() => null);
			addToast(
				'error',
				translateCode($t, `settings.${error?.errors?.[0]?.code}`, 'settings.generic_error')
			);
		}
	}

	async function primaryEmail(email: { email: string; verified?: boolean; primary?: boolean }) {
		const res = await fetch('/api/auth/browser/v1/account/email', {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ email: email.email, primary: true })
		});
		if (res.ok) {
			addToast('success', $t('settings.email_set_primary'));
			emails = emails.map((e) => ({ ...e, primary: e.email === email.email }));
		} else {
			addToast('error', $t('settings.email_set_primary_error'));
		}
	}

	async function disableMfa() {
		if (isDisablingMfa) return;
		isDisablingMfa = true;
		try {
			const res = await fetch('/api/auth/browser/v1/account/authenticators/totp', {
				method: 'DELETE',
				credentials: 'include'
			});
			if (res.ok) {
				mfaDisableNeedsReauth = false;
				mfaDisablePassword = '';
				mfaDisableReauthError = false;
				addToast('success', $t('settings.mfa_disabled'));
				mfaEnabled = false;
				return;
			}

			let body: unknown = null;
			try {
				body = await res.json();
			} catch {
				/* ignore parse errors */
			}

			if (isReauthRequired(res, body)) {
				if (user?.has_password === false) {
					mfaDisableNeedsReauth = false;
					addToast('error', $t('settings.reset_session_error'));
					return;
				}
				mfaDisableNeedsReauth = true;
				addToast('info', $t('settings.reauth_required_disable_desc'));
				return;
			}

			addToast('error', $t('settings.generic_error'));
		} finally {
			isDisablingMfa = false;
		}
	}

	async function verifyMfaDisablePassword() {
		if (!mfaDisablePassword || isVerifyingMfaDisablePassword) return;
		isVerifyingMfaDisablePassword = true;
		mfaDisableReauthError = false;
		try {
			const { ok, status } = await reauthenticateWithPassword(mfaDisablePassword);
			if (ok) {
				mfaDisableNeedsReauth = false;
				mfaDisablePassword = '';
				mfaDisableReauthError = false;
				addToast('success', $t('settings.reauth_success'));
				await disableMfa();
				return;
			}
			if (status === 400) {
				mfaDisableReauthError = true;
				return;
			}
			addToast('error', $t('settings.generic_error'));
		} finally {
			isVerifyingMfaDisablePassword = false;
		}
	}

	function cancelMfaDisableReauth() {
		mfaDisableNeedsReauth = false;
		mfaDisablePassword = '';
		mfaDisableReauthError = false;
	}

	async function createApiKey() {
		if (!newApiKeyName.trim()) return;
		const res = await fetch('/api/account/api-keys/', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ name: newApiKeyName.trim() })
		});
		if (res.ok) {
			const created = await res.json();
			newlyCreatedKey = created.key;
			keyCopied = false;
			apiKeys = [
				...apiKeys,
				{
					id: created.id,
					name: created.name,
					key_prefix: created.key_prefix,
					created_at: created.created_at,
					last_used_at: created.last_used_at
				}
			];
			newApiKeyName = '';
		} else {
			addToast('error', $t('api_keys.create_error'));
		}
	}

	async function copyKey() {
		if (!newlyCreatedKey) return;
		try {
			await navigator.clipboard.writeText(newlyCreatedKey);
			keyCopied = true;
			setTimeout(() => (keyCopied = false), 2000);
		} catch {
			addToast('error', $t('api_keys.copy_error'));
		}
	}

	let askingRevokeKey = $state(false);
	let revokingKey = $state<APIKey | null>(null);

	async function deleteApiKey() {
		const key = revokingKey;
		if (!key) return;
		const res = await fetch(`/api/account/api-keys/${key.id}/`, { method: 'DELETE' }).catch(
			() => null
		);
		if (res?.ok) {
			apiKeys = apiKeys.filter((k) => k.id !== key.id);
			addToast('success', $t('api_keys.key_revoked'));
		} else {
			addToast('error', $t('api_keys.revoke_error'));
		}
	}

	async function revokeSessions(ids: number[]) {
		if (!ids.length || isRevokingSession) return;
		isRevokingSession = true;
		try {
			const res = await fetch('/api/auth/browser/v1/auth/sessions', {
				method: 'DELETE',
				headers: { 'Content-Type': 'application/json' },
				credentials: 'include',
				body: JSON.stringify({ sessions: ids })
			});
			if (res.status === 401) {
				await goto('/login');
				return;
			}
			if (!res.ok) {
				addToast('error', $t('settings.sessions_revoke_error'));
				return;
			}
			const payload = await res.json();
			sessions = Array.isArray(payload?.data)
				? payload.data
				: sessions.filter((s) => !ids.includes(s.id));
			addToast(
				'success',
				ids.length > 1 ? $t('settings.sessions_others_revoked') : $t('settings.sessions_revoked')
			);
		} catch {
			addToast('error', $t('settings.sessions_revoke_error'));
		} finally {
			isRevokingSession = false;
		}
	}

	function revokeSession(id: number) {
		return revokeSessions([id]);
	}

	let askingRevokeOthers = $state(false);

	function revokeOtherSessions() {
		askingRevokeOthers = true;
	}

	function confirmRevokeOtherSessions() {
		const otherIds = sessions.filter((s) => !s.is_current).map((s) => s.id);
		return revokeSessions(otherIds);
	}
</script>

<svelte:head>
	<meta
		name="description"
		content="Manage your AdventureLog profile, security, integrations, data, and account settings."
	/>
</svelte:head>

{#if aboutOpen}
	<AboutModal on:close={() => (aboutOpen = false)} />
{/if}

{#if pendingPrivate}
	<DeleteWarning
		title={$t('traveler_impact.privacy_confirm')}
		button_text={$t('settings.privacy_make_private')}
		description={privacyConfirmText()}
		is_warning
		on:close={() => (pendingPrivate = false)}
		on:confirm={() => saveNow({ profile_visibility: 'private' })}
	/>
{/if}

{#if askingRevokeOthers}
	<DeleteWarning
		title={$t('settings.sessions_revoke_others')}
		button_text={$t('settings.sessions_revoke')}
		description={$t('settings.sessions_revoke_others_confirm')}
		on:close={() => (askingRevokeOthers = false)}
		on:confirm={confirmRevokeOtherSessions}
	/>
{/if}

{#if askingRevokeKey && revokingKey}
	<DeleteWarning
		title={$t('api_keys.revoke_title', { values: { name: revokingKey.name } })}
		button_text={$t('api_keys.revoke')}
		description={$t('api_keys.revoke_confirm')}
		is_warning
		on:close={() => (askingRevokeKey = false)}
		on:confirm={deleteApiKey}
	/>
{/if}

{#if isMFAModalOpen}
	<TotpModal {user} on:close={() => (isMFAModalOpen = false)} bind:is_enabled={mfaEnabled} />
{/if}

<div class="min-h-screen bg-gradient-to-br from-base-200 via-base-100 to-base-200">
	<!-- Below `lg` an open section is a page of its own, with the way back above its name. -->
	{#if chosen}
		<div class="lg:hidden">
			<PageHeader
				title={sectionLabel}
				trail={[{ label: $t('settings.settings_page'), href: '/settings' }]}
			/>
		</div>
	{/if}
	<div class={chosen ? 'max-lg:hidden lg:contents' : 'contents'}>
		<PageHeader title={$t('settings.settings_page')} icon={Cog} />
	</div>

	<div class="mx-auto max-w-6xl px-3 py-2 sm:px-6 sm:py-6">
		<div class="flex gap-6">
			<aside class={['shrink-0 max-lg:w-full lg:w-64', chosen && 'max-lg:hidden']}>
				<SettingsNav {activeSection} isStaff={user.is_staff} onAbout={() => (aboutOpen = true)} />
			</aside>

			<div class={['min-w-0 flex-1', !chosen && 'max-lg:hidden']}>
				{#if activeSection === 'profile'}
					<ProfileSettingsPanel
						{user}
						onSaveDetails={saveDetails}
						onProfileVisibilityChange={changeProfileVisibility}
						{privacyPreview}
						allowPublicAccess={loaded.allowPublicAccess}
					/>
				{:else if activeSection === 'preferences'}
					<PreferencesSettingsPanel {user} onSave={saveNow} />
				{:else if activeSection === 'security'}
					<div class="space-y-4 sm:space-y-6">
						<EmailsSettingsPanel
							{emails}
							bind:newEmail={new_email}
							onVerify={verifyEmail}
							onMakePrimary={primaryEmail}
							onRemove={removeEmail}
							onAdd={addEmail}
						/>
						<SecuritySettingsPanel
							{user}
							{emails}
							authenticators={mfaEnabled}
							socialProviders={loaded.socialProviders ?? []}
							publicUrl={loaded.publicUrl}
							passwordPolicy={loaded.passwordPolicy}
							bind:newPassword
							bind:confirmPassword
							{apiKeys}
							bind:newApiKeyName
							{newlyCreatedKey}
							{keyCopied}
							{sessions}
							{isRevokingSession}
							{mfaDisableNeedsReauth}
							bind:mfaDisablePassword
							{mfaDisableReauthError}
							{isDisablingMfa}
							{isVerifyingMfaDisablePassword}
							onEnableMfa={() => (isMFAModalOpen = true)}
							onDisableMfa={disableMfa}
							onVerifyMfaDisablePassword={verifyMfaDisablePassword}
							onCancelMfaDisableReauth={cancelMfaDisableReauth}
							onDisablePassword={setPasswordDisabled}
							onCreateApiKey={createApiKey}
							onCopyKey={copyKey}
							onDeleteApiKey={(key) => {
								revokingKey = key;
								askingRevokeKey = true;
							}}
							onRevokeSession={revokeSession}
							onRevokeOtherSessions={revokeOtherSessions}
							onDismissNewKey={() => {
								newlyCreatedKey = null;
								keyCopied = false;
							}}
						/>
						<DangerZoneSettingsPanel {user} bind:open={deletionOpen} {deletionPreview} />
					</div>
				{:else if activeSection === 'integrations'}
					<IntegrationsSettings
						{user}
						googleMapsEnabled={loaded.googleMapsEnabled}
						photonEnabled={loaded.photonEnabled}
						stravaGlobalEnabled={loaded.stravaGlobalEnabled}
						bind:immichIntegration
						bind:stravaUserEnabled
						bind:wandererEnabled
						bind:wandererIntegration
						bind:endurainEnabled
						bind:endurainIntegration
					/>
				{:else if activeSection === 'data'}
					<DataSettingsPanel
						{mediaUsage}
						bind:isRestoring
						onRestoreAccepted={followRestore}
						onUpdateRegions={checkVisitedRegions}
					/>
				{:else if activeSection === 'admin'}
					<AdminSettingsPanel publicUrl={loaded.publicUrl} />
				{/if}
			</div>
		</div>
	</div>
</div>
