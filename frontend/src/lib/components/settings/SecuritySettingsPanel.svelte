<script lang="ts">
	import { enhance } from '$app/forms';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import type { APIKey, AuthUserSession, User } from '#lib/types.js';
	import PasswordRequirements from '#lib/components/auth/PasswordRequirements.svelte';
	import SettingsCard from './SettingsCard.svelte';
	import Check from '~icons/mdi/check';
	import Close from '~icons/mdi/close';
	import ContentCopy from '~icons/mdi/content-copy';
	import Key from '~icons/mdi/key-outline';
	import LinkVariant from '~icons/mdi/link-variant';
	import Lock from '~icons/mdi/lock-outline';
	import Monitor from '~icons/mdi/monitor-cellphone';
	import OpenInNew from '~icons/mdi/open-in-new';
	import ShieldCheck from '~icons/mdi/shield-check-outline';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';

	type Provider = { name: string; usage_required: boolean };
	type PasswordPolicy = { min_length: number; validators_enabled: boolean };

	interface Props {
		user: User;
		emails: { email: string; verified?: boolean; primary?: boolean }[];
		authenticators: boolean;
		socialProviders: Provider[];
		publicUrl: string;
		passwordPolicy: PasswordPolicy;
		newPassword: string;
		confirmPassword: string;
		apiKeys: APIKey[];
		newApiKeyName: string;
		newlyCreatedKey: string | null;
		keyCopied: boolean;
		sessions: AuthUserSession[];
		isRevokingSession?: boolean;
		onRevokeSession: (id: number) => void;
		onRevokeOtherSessions: () => void;
		onEnableMfa: () => void;
		onDisableMfa: () => void;
		onVerifyMfaDisablePassword: () => void;
		onCancelMfaDisableReauth: () => void;
		onDisablePassword: (disabled: boolean) => void;
		onCreateApiKey: () => void;
		onCopyKey: () => void;
		onDeleteApiKey: (key: APIKey) => void;
		onDismissNewKey: () => void;
		mfaDisableNeedsReauth?: boolean;
		mfaDisablePassword?: string;
		mfaDisableReauthError?: boolean;
		isDisablingMfa?: boolean;
		isVerifyingMfaDisablePassword?: boolean;
	}

	let {
		user,
		emails,
		authenticators,
		socialProviders,
		publicUrl,
		passwordPolicy,
		newPassword = $bindable(),
		confirmPassword = $bindable(),
		apiKeys,
		newApiKeyName = $bindable(),
		newlyCreatedKey,
		keyCopied,
		sessions,
		isRevokingSession = false,
		onRevokeSession,
		onRevokeOtherSessions,
		onEnableMfa,
		onDisableMfa,
		onVerifyMfaDisablePassword,
		onCancelMfaDisableReauth,
		onDisablePassword,
		onCreateApiKey,
		onCopyKey,
		onDeleteApiKey,
		onDismissNewKey,
		mfaDisableNeedsReauth = false,
		mfaDisablePassword = $bindable(''),
		mfaDisableReauthError = false,
		isDisablingMfa = false,
		isVerifyingMfaDisablePassword = false
	}: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(user));

	function sessionDeviceLabel(userAgent: string): string {
		const ua = userAgent?.trim() ?? '';
		if (!ua) return '';

		let browser = '';

		if (/Edg\//.test(ua)) browser = 'Edge';
		else if (/Chrome\//.test(ua) && !/Chromium\//.test(ua)) browser = 'Chrome';
		else if (/Firefox\//.test(ua)) browser = 'Firefox';
		else if (/Safari\//.test(ua) && !/Chrome\//.test(ua)) browser = 'Safari';

		let os = '';

		if (/Windows/.test(ua)) os = 'Windows';
		else if (/Android/.test(ua)) os = 'Android';
		else if (/iPhone|iPad|iPod/.test(ua)) os = 'iOS';
		else if (/Mac OS X/.test(ua)) os = 'macOS';
		else if (/Linux/.test(ua)) os = 'Linux';
		if (browser && os) return `${browser} on ${os}`;
		if (browser || os) return browser || os;
		return ua.length > 80 ? `${ua.slice(0, 80)}…` : ua;
	}

	const hasVerifiedEmail = $derived(emails.some((e) => e.verified));
	let hasOtherSessions = $derived(sessions.some((s) => !s.is_current));
</script>

<SettingsCard
	icon={Lock}
	title={$t('settings.change_password')}
	description={$t('settings.pass_change_desc')}
>
	<form method="post" action="?/changePassword" use:enhance class="max-w-xl space-y-4">
		{#if user.has_password}
			<div class="flex flex-col">
				<label class="field-label" for="settings-current-password"
					>{$t('settings.current_password')}</label
				>
				<input
					id="settings-current-password"
					type="password"
					name="current_password"
					class="input w-full"
					placeholder={$t('settings.enter_current_password')}
				/>
			</div>
		{/if}
		<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
			<div class="flex flex-col">
				<label class="field-label" for="settings-new-password">{$t('settings.new_password')}</label>
				<input
					id="settings-new-password"
					type="password"
					name="password1"
					class="input w-full"
					minlength={passwordPolicy.min_length}
					bind:value={newPassword}
				/>
			</div>
			<div class="flex flex-col">
				<label class="field-label" for="settings-confirm-password"
					>{$t('settings.confirm_new_password')}</label
				>
				<input
					id="settings-confirm-password"
					type="password"
					name="password2"
					class="input w-full"
					minlength={passwordPolicy.min_length}
					bind:value={confirmPassword}
				/>
			</div>
		</div>
		<PasswordRequirements policy={passwordPolicy} password={newPassword} />

		{#if page.form?.changePasswordError}
			<div class="alert alert-soft alert-error">
				<span
					>{$t(page.form.changePasswordError, {
						values: page.form.changePasswordValues ?? {}
					})}</span
				>
			</div>
		{/if}
		<div>
			<button class="btn btn-primary">{$t('settings.password_change')}</button>
			<p class="field-hint">{$t('settings.password_change_logout_warning')}</p>
		</div>
	</form>
</SettingsCard>

<SettingsCard
	icon={Monitor}
	title={$t('settings.sessions_title')}
	description={$t('settings.sessions_desc')}
>
	<div class="space-y-3">
		{#each sessions as session (session.id)}
			<div class="flex items-center justify-between p-4 bg-base-200 rounded-xl gap-4 flex-wrap">
				<div class="min-w-0">
					<p class="font-semibold truncate">
						{sessionDeviceLabel(session.user_agent) || $t('settings.sessions_unknown_device')}
					</p>
					<p class="text-sm text-base-content/70">
						{session.ip} · {formatDisplayDate(
							new Date(session.created_at * 1000).toISOString().split('T')[0],
							dateFormat
						)}
					</p>
				</div>
				{#if session.is_current}
					<span class="badge badge-success">{$t('settings.sessions_current')}</span>
				{:else}
					<button
						class="btn btn-outline btn-sm shrink-0"
						onclick={() => onRevokeSession(session.id)}
						disabled={isRevokingSession}
					>
						{$t('settings.sessions_revoke')}
					</button>
				{/if}
			</div>
		{/each}
	</div>
	{#if hasOtherSessions}
		<button
			class="btn btn-outline mt-4"
			onclick={onRevokeOtherSessions}
			disabled={isRevokingSession}
		>
			{$t('settings.sessions_revoke_others')}
		</button>
	{:else}
		<p class="text-base-content/70 mt-4">{$t('settings.sessions_empty')}</p>
	{/if}
</SettingsCard>

<SettingsCard
	icon={ShieldCheck}
	title={$t('settings.mfa_page_title')}
	description={$t('settings.mfa_desc')}
>
	<div class="flex items-center justify-between p-4 bg-base-200 rounded-xl gap-4 flex-wrap">
		<div class="flex items-center gap-4">
			<span class="badge {authenticators ? 'badge-success' : 'badge-ghost'}">
				{$t(authenticators ? 'settings.enabled' : 'settings.disabled')}
			</span>
			<span class="font-medium">
				{authenticators ? $t('settings.mfa_is_enabled') : $t('settings.mfa_not_enabled')}
			</span>
		</div>
		{#if !authenticators}
			<button class="btn btn-primary" onclick={onEnableMfa} disabled={!hasVerifiedEmail}>
				{$t('settings.enable_mfa')}
			</button>
		{:else}
			<button
				class="btn btn-outline"
				onclick={onDisableMfa}
				disabled={isDisablingMfa || mfaDisableNeedsReauth}
			>
				{$t('settings.disable_mfa')}
			</button>
		{/if}
	</div>
	{#if mfaDisableNeedsReauth}
		<div class="mt-4 p-4 bg-base-200 rounded-xl border border-warning/40 space-y-3 max-w-md">
			<div>
				<h3 class="font-semibold">{$t('settings.reauth_required_title')}</h3>
				<p class="text-sm text-base-content/70 mt-1">
					{$t('settings.reauth_required_disable_desc')}
				</p>
			</div>
			<div class="flex flex-col">
				<label class="field-label" for="settings-mfa-disable-password"
					>{$t('settings.current_password')}</label
				>
				<input
					id="settings-mfa-disable-password"
					type="password"
					class="input w-full"
					placeholder={$t('settings.enter_current_password')}
					autocomplete="current-password"
					bind:value={mfaDisablePassword}
					onkeydown={(e) => e.key === 'Enter' && onVerifyMfaDisablePassword()}
					disabled={isVerifyingMfaDisablePassword}
				/>
				{#if mfaDisableReauthError}
					<p class="text-sm text-error mt-1">
						{$t('settings.reauth_incorrect_password')}
					</p>
				{/if}
			</div>
			<div class="flex gap-2 flex-wrap">
				<button
					class="btn btn-primary"
					onclick={onVerifyMfaDisablePassword}
					disabled={!mfaDisablePassword || isVerifyingMfaDisablePassword}
				>
					{isVerifyingMfaDisablePassword ? '…' : $t('settings.reauth_verify')}
				</button>
				<button
					class="btn btn-outline"
					onclick={onCancelMfaDisableReauth}
					disabled={isVerifyingMfaDisablePassword}
				>
					{$t('about.close')}
				</button>
			</div>
		</div>
	{/if}
	{#if !authenticators && !hasVerifiedEmail}
		<p class="field-hint">{$t('settings.no_verified_email_warning')}</p>
	{/if}
</SettingsCard>

{#if socialProviders?.length > 0}
	<SettingsCard
		icon={LinkVariant}
		title={$t('settings.sign_in_methods')}
		description={$t('settings.social_auth_desc_1')}
	>
		<div class="p-4 bg-base-200 rounded-xl mb-4">
			<div class="flex items-center justify-between gap-4 flex-wrap">
				<div>
					<h3 class="font-semibold">{$t('settings.password_auth')}</h3>
					<p class="text-sm text-base-content/70">
						{user.disable_password || socialProviders.some((p) => p.usage_required)
							? $t('settings.password_login_disabled')
							: $t('settings.password_login_enabled')}
					</p>
				</div>
				<input
					type="checkbox"
					aria-label={$t('settings.password_disable')}
					checked={user.disable_password}
					onchange={(e) => onDisablePassword(e.currentTarget.checked)}
					disabled={socialProviders.some((p) => p.usage_required)}
					class="toggle toggle-primary"
				/>
			</div>
			{#if user.disable_password}
				<div class="alert alert-soft alert-warning mt-4 py-2">
					<span class="text-sm">{$t('settings.password_disable_warning')}</span>
				</div>
			{/if}
		</div>
		<a
			class="btn btn-outline"
			href={`${publicUrl}/accounts/social/connections/`}
			target="_blank"
			rel="noreferrer"
		>
			{$t('settings.launch_account_connections')}
			<OpenInNew class="h-4 w-4" />
		</a>
	</SettingsCard>
{/if}

<SettingsCard icon={Key} title={$t('api_keys.title')} description={$t('api_keys.description')}>
	{#if newlyCreatedKey}
		<div class="mb-6 rounded-2xl border border-warning/40 bg-warning/5 overflow-hidden">
			<div
				class="flex items-center justify-between px-5 py-3 bg-warning/10 border-b border-warning/20"
			>
				<span class="text-sm font-semibold text-caution">{$t('api_keys.new_key_title')}</span>
				<button
					type="button"
					class="btn btn-square btn-ghost btn-sm"
					aria-label={$t('about.close')}
					onclick={onDismissNewKey}
				>
					<Close class="h-4 w-4" />
				</button>
			</div>
			<div class="px-5 py-4">
				<div class="flex items-center gap-2 bg-base-200 rounded-xl px-4 py-3">
					<code class="flex-1 text-sm font-mono break-all select-all">{newlyCreatedKey}</code>
					<button class="btn btn-sm {keyCopied ? 'btn-success' : 'btn-ghost'}" onclick={onCopyKey}>
						{#if keyCopied}<Check class="h-4 w-4" />{:else}<ContentCopy class="h-4 w-4" />{/if}
						{keyCopied ? $t('api_keys.copied') : $t('api_keys.copy')}
					</button>
				</div>
			</div>
		</div>
	{/if}
	{#if apiKeys.length > 0}
		<div class="space-y-3 mb-6">
			{#each apiKeys as key (key.id)}
				<div class="flex items-center justify-between p-4 bg-base-200 rounded-xl gap-4">
					<div class="min-w-0">
						<p class="font-semibold truncate">{key.name}</p>
						<p class="text-sm font-mono text-base-content/70">{key.key_prefix}…</p>
					</div>
					<button class="btn btn-outline btn-sm shrink-0" onclick={() => onDeleteApiKey(key)}>
						{$t('api_keys.revoke')}
					</button>
				</div>
			{/each}
		</div>
	{:else}
		<p class="text-base-content/70 mb-6">{$t('api_keys.no_keys')}</p>
	{/if}
	<div class="flex gap-3 flex-col sm:flex-row">
		<input
			type="text"
			bind:value={newApiKeyName}
			aria-label={$t('api_keys.key_name_placeholder')}
			placeholder={$t('api_keys.key_name_placeholder')}
			class="input w-full sm:flex-1"
			maxlength="100"
		/>
		<button class="btn btn-primary" onclick={onCreateApiKey} disabled={!newApiKeyName.trim()}>
			{$t('api_keys.create')}
		</button>
	</div>
</SettingsCard>
