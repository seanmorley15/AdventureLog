<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { addToast } from '#lib/toasts.js';
	import { copyToClipboard as clipboardCopy } from '#lib/index.js';
	import { isReauthRequired, reauthenticateWithPassword } from '#lib/reauthenticate.js';
	import { createEventDispatcher } from 'svelte';
	const dispatch = createEventDispatcher();
	import { onMount } from 'svelte';
	// @ts-ignore
	import QRCode from 'qrcode';
	import { t } from 'svelte-i18n';
	import type { User } from '#lib/types.js';
	let secret: string | null = $state(null);
	let qrCodeDataUrl: string | null = $state(null);
	let totpUrl: string | null = null;
	let first_code: string = $state('');
	let recovery_codes: string[] = $state([]);
	let needsReauth: boolean = $state(false);
	let reauthPassword: string = $state('');
	let reauthPasswordError: boolean = $state(false);
	let isVerifyingPassword: boolean = $state(false);
	let isSendingTotp: boolean = $state(false);

	import Copy from '~icons/mdi/content-copy';
	import Key from '~icons/mdi/key';
	import QrCode from '~icons/mdi/qrcode';
	import Warning from '~icons/mdi/alert';
	import Shield from '~icons/mdi/shield-account';
	import Backup from '~icons/mdi/backup-restore';
	import Lock from '~icons/mdi/lock';
	interface Props {
		user?: User | null;
		is_enabled: boolean;
	}

	let { user = null, is_enabled = $bindable() }: Props = $props();

	onMount(() => {
		fetchSetupInfo();
	});

	async function generateQRCode(secret: string | null) {
		try {
			if (secret) {
				qrCodeDataUrl = await QRCode.toDataURL(secret);
			}
		} catch (error) {
			console.error('Error generating QR code:', error);
		}
	}

	async function fetchSetupInfo() {
		const res = await fetch('/api/auth/browser/v1/account/authenticators/totp', {
			method: 'GET'
		});
		const data = await res.json();
		if (res.status == 404) {
			secret = data.meta.secret;
			totpUrl = `otpauth://totp/AdventureLog:${user?.username}?secret=${secret}&issuer=AdventureLog`;
			generateQRCode(totpUrl);
		} else if (res.ok) {
			close();
		} else {
			addToast('error', $t('settings.generic_error'));
		}
	}

	async function sendTotp() {
		if (isSendingTotp) return;
		isSendingTotp = true;
		try {
			const res = await fetch('/api/auth/browser/v1/account/authenticators/totp', {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({
					code: first_code
				}),
				credentials: 'include'
			});
			if (res.ok) {
				needsReauth = false;
				reauthPassword = '';
				reauthPasswordError = false;
				addToast('success', $t('settings.mfa_enabled'));
				is_enabled = true;
				getRecoveryCodes();
				return;
			}

			let data: unknown = null;
			try {
				data = await res.json();
			} catch {
				/* ignore parse errors */
			}

			if (isReauthRequired(res, data)) {
				if (user?.has_password === false) {
					needsReauth = false;
					addToast('error', $t('settings.reset_session_error'));
					return;
				}
				needsReauth = true;
				addToast('info', $t('settings.reauth_required_desc'));
				return;
			}

			if (res.status === 400) {
				addToast('error', $t('settings.invalid_code'));
				return;
			}

			addToast('error', $t('settings.generic_error'));
		} finally {
			isSendingTotp = false;
		}
	}

	async function verifyReauthPassword() {
		if (!reauthPassword || isVerifyingPassword) return;
		isVerifyingPassword = true;
		reauthPasswordError = false;
		try {
			const { ok, status } = await reauthenticateWithPassword(reauthPassword);
			if (ok) {
				needsReauth = false;
				reauthPassword = '';
				reauthPasswordError = false;
				addToast('success', $t('settings.reauth_success'));
				await sendTotp();
				return;
			}
			if (status === 400) {
				reauthPasswordError = true;
				return;
			}
			addToast('error', $t('settings.generic_error'));
		} finally {
			isVerifyingPassword = false;
		}
	}

	async function getRecoveryCodes() {
		const res = await fetch('/api/auth/browser/v1/account/authenticators/recovery-codes', {
			method: 'GET'
		});
		if (res.ok) {
			let data = await res.json();
			recovery_codes = data.data.unused_codes;
		} else {
			addToast('error', $t('settings.generic_error'));
		}
	}

	function close() {
		dispatch('close');
	}

	async function copyToClipboard(copyText: string | null) {
		if (copyText) {
			try {
				await clipboardCopy(copyText);
				addToast('success', $t('adventures.copied_to_clipboard'));
			} catch {
				addToast('error', $t('adventures.copy_failed'));
			}
		}
	}
</script>

<!-- The recovery codes show once: only the button closes them, not a stray click or Escape. -->
<AppDialog
	icon={Shield}
	title={$t('settings.enable_mfa')}
	subtitle={is_enabled ? $t('settings.mfa_already_enabled') : $t('settings.secure_your_account')}
	busy={recovery_codes.length > 0}
	onClose={close}
>
	<div class="space-y-6">
		<!-- QR Code Section -->
		{#if qrCodeDataUrl && !is_enabled}
			<section>
				<div class="flex flex-col items-center text-center">
					<h3 class="mb-3 text-lg font-bold flex items-center gap-2">
						<QrCode class="w-6 h-6 text-primary" />
						{$t('settings.scan_qr_code')}
					</h3>
					<div class="p-4 bg-white rounded-xl border border-base-300 mb-4">
						<img src={qrCodeDataUrl} alt="QR Code" class="h-48 w-48" />
					</div>
					<p class="text-base-content/70 max-w-md">
						{$t('settings.scan_with_authenticator_app')}
					</p>
				</div>
			</section>
		{/if}

		<!-- Secret Key Section -->
		{#if secret && !is_enabled}
			<section>
				<h3 class="mb-3 text-lg font-bold flex items-center gap-2">
					<Key class="w-5 h-5 text-primary" />
					{$t('settings.manual_entry')}
				</h3>
				<div class="flex items-center gap-3">
					<div class="flex-1">
						<input type="text" value={secret} class="input w-full font-mono text-sm" readonly />
					</div>
					<button class="btn btn-outline" onclick={() => copyToClipboard(secret)}>
						<Copy class="w-4 h-4" />
						{$t('settings.copy')}
					</button>
				</div>
			</section>
		{/if}

		<!-- Verification Code Section -->
		{#if !is_enabled}
			<section>
				<h3 class="mb-3 text-lg font-bold flex items-center gap-2">
					<Shield class="w-5 h-5 text-primary" />
					{$t('settings.verify_setup')}
				</h3>
				<div class="flex flex-col">
					<!-- svelte-ignore a11y_label_has_associated_control -->
					<label class="field-label">{$t('settings.authenticator_code')}</label>
					<input
						type="text"
						placeholder={$t('settings.enter_6_digit_code')}
						class="input font-mono text-center text-lg tracking-widest"
						bind:value={first_code}
						maxlength="6"
					/>
					<!-- svelte-ignore a11y_label_has_associated_control -->
					<label class="field-hint">{$t('settings.enter_code_from_app')}</label>
				</div>
			</section>
		{/if}

		<!-- Password reauthentication -->
		{#if needsReauth}
			<section>
				<h3 class="mb-2 text-lg font-bold flex items-center gap-2">
					<Lock class="w-5 h-5 text-warning" />
					{$t('settings.reauth_required_title')}
				</h3>
				<p class="text-sm text-base-content/70 mb-4">
					{$t('settings.reauth_required_desc')}
				</p>
				<div class="flex flex-col max-w-md">
					<!-- svelte-ignore a11y_label_has_associated_control -->
					<label class="field-label">{$t('settings.current_password')}</label>
					<input
						type="password"
						class="input"
						placeholder={$t('settings.enter_current_password')}
						autocomplete="current-password"
						bind:value={reauthPassword}
						onkeydown={(e) => e.key === 'Enter' && verifyReauthPassword()}
						disabled={isVerifyingPassword}
					/>
					{#if reauthPasswordError}
						<!-- svelte-ignore a11y_label_has_associated_control -->
						<p class="text-sm text-error mt-1">{$t('settings.reauth_incorrect_password')}</p>
					{/if}
				</div>
				<div class="mt-4">
					<button
						class="btn btn-warning gap-2"
						onclick={verifyReauthPassword}
						disabled={!reauthPassword || isVerifyingPassword}
					>
						<Lock class="w-4 h-4" />
						{isVerifyingPassword ? '…' : $t('settings.reauth_verify')}
					</button>
				</div>
			</section>
		{/if}

		<!-- Recovery Codes Section -->
		{#if recovery_codes.length > 0}
			<section>
				<div class="flex items-center justify-between mb-4">
					<h3 class="text-lg font-bold flex items-center gap-2">
						<Backup class="w-5 h-5 text-primary" />
						{$t('settings.recovery_codes')}
					</h3>
					<button
						class="btn btn-outline btn-sm"
						onclick={() => copyToClipboard(recovery_codes.join(', '))}
					>
						<Copy class="w-4 h-4" />
						{$t('settings.copy_all')}
					</button>
				</div>

				<div class="alert alert-warning mb-4">
					<Warning class="w-5 h-5" />
					<div>
						<h4 class="font-semibold">{$t('settings.important')}</h4>
						<p class="text-sm">{$t('settings.recovery_codes_desc')}</p>
					</div>
				</div>

				<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
					{#each recovery_codes as code, index (code)}
						<div class="relative group">
							<input
								type="text"
								value={code}
								class="input input-sm w-full font-mono text-center pr-10"
								readonly
							/>
							<button
								class="absolute right-2 top-1/2 -translate-y-1/2 btn btn-ghost btn-xs"
								onclick={() => copyToClipboard(code)}
							>
								<Copy class="w-3 h-3" />
							</button>
							<span
								class="absolute -top-2 -left-2 bg-base-content text-base-100 rounded-full w-5 h-5 text-xs flex items-center justify-center font-bold"
							>
								{index + 1}
							</span>
						</div>
					{/each}
				</div>
			</section>
		{/if}
	</div>
	{#snippet footer({ close: cancel })}
		{#if is_enabled}
			<button type="button" class="btn btn-primary" onclick={close}>{$t('adventures.done')}</button>
		{:else}
			<button type="button" class="btn btn-outline" onclick={cancel}>
				{$t('adventures.cancel')}
			</button>
			<button
				type="button"
				class="btn btn-primary"
				onclick={sendTotp}
				disabled={isSendingTotp || needsReauth || first_code.length < 6}
			>
				{#if isSendingTotp}<span class="loading loading-spinner loading-sm"></span>{/if}
				{$t('settings.enable_mfa')}
			</button>
		{/if}
	{/snippet}
</AppDialog>
