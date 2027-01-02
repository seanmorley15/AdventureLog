<script lang="ts">
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import AuthCard from '#lib/components/auth/AuthCard.svelte';
	import AuthForm from '#lib/components/auth/AuthForm.svelte';
	import PasswordRequirements from '#lib/components/auth/PasswordRequirements.svelte';
	import { signupLegalRequired } from '#lib/signup-legal.js';
	import { translateCode } from '#lib/translate-code.js';
	import AccountPlus from '~icons/mdi/account-plus-outline';
	import AlertCircle from '~icons/mdi/alert-circle-outline';
	import EmailOutline from '~icons/mdi/email-outline';

	let { data } = $props();

	const form = $derived(page.form);
	const invite = $derived(data.inviteSignup);
	const legal = $derived(data.signupLegalLinks);

	let password = $state('');

	const notice = $derived(
		form?.message
			? ({
					tone: 'error',
					text: translateCode($t, form.message, 'auth.signup_error', form.values)
				} as const)
			: null
	);
	const inviteProblem = $derived.by(() => {
		if (!invite || invite.valid) return null;
		if (invite.expired) return $t('auth.invite_expired_desc');
		if (invite.accepted) return $t('auth.invite_accepted_desc');
		if (invite.registered) return $t('auth.invite_registered_desc');
		return $t('auth.invite_invalid_desc');
	});
</script>

<svelte:head>
	<meta
		name="description"
		content="Sign up for AdventureLog to explore the world and document your adventures!"
	/>
</svelte:head>

{#snippet login()}
	<a href="/login" class="btn w-full btn-primary">{$t('auth.login')}</a>
{/snippet}

{#if form?.email_verification_required}
	<AuthCard
		title={$t('auth.check_email')}
		text={$t('auth.check_email_verify')}
		icon={EmailOutline}
		tone="success"
		scene={data.scene}
		children={login}
	/>
{:else if inviteProblem}
	<AuthCard
		title={$t('auth.invite_invalid_title')}
		text={inviteProblem}
		icon={AlertCircle}
		tone="warning"
		scene={data.scene}
		children={login}
	>
		{#snippet links()}
			{#if !data.is_disabled}
				<a href="/signup" class="link link-primary">{$t('auth.create_account')}</a>
			{/if}
		{/snippet}
	</AuthCard>
{:else if data.is_disabled}
	<AuthCard
		title={$t('auth.registration_disabled')}
		text={data.is_disabled_message ?? undefined}
		icon={AlertCircle}
		tone="warning"
		scene={data.scene}
		children={login}
	/>
{:else}
	<AuthCard
		title={invite ? $t('auth.invite_signup_title') : $t('auth.signup')}
		text={invite ? $t('auth.invite_signup_desc') : undefined}
		icon={AccountPlus}
		scene={data.scene}
		{notice}
	>
		<AuthForm submit={$t('auth.signup')}>
			{#if data.invite_key}
				<input type="hidden" name="invite_key" value={data.invite_key} />
			{/if}
			<div>
				<label class="field-label" for="username">{$t('auth.username')}</label>
				<input
					name="username"
					id="username"
					type="text"
					class="input w-full"
					autocomplete="username"
					autocapitalize="none"
					aria-invalid={form?.field === 'username' || undefined}
					required
				/>
			</div>
			<div>
				<label class="field-label" for="email">{$t('auth.email')}</label>
				<input
					name="email"
					id="email"
					type="email"
					class="input w-full"
					autocomplete="email"
					aria-invalid={form?.field === 'email' || undefined}
					value={invite?.email ?? ''}
					readonly={!!invite}
					required
				/>
			</div>
			<div class="grid grid-cols-2 gap-3">
				<div>
					<label class="field-label" for="first_name">{$t('auth.first_name')}</label>
					<input
						name="first_name"
						id="first_name"
						type="text"
						class="input w-full"
						autocomplete="given-name"
						required
					/>
				</div>
				<div>
					<label class="field-label" for="last_name">{$t('auth.last_name')}</label>
					<input
						name="last_name"
						id="last_name"
						type="text"
						class="input w-full"
						autocomplete="family-name"
						required
					/>
				</div>
			</div>
			<div>
				<label class="field-label" for="password">{$t('auth.password')}</label>
				<input
					type="password"
					name="password1"
					id="password"
					class="input w-full"
					autocomplete="new-password"
					minlength={data.passwordPolicy.min_length}
					bind:value={password}
					required
				/>
			</div>
			<PasswordRequirements policy={data.passwordPolicy} {password} />
			<div>
				<label class="field-label" for="password2">{$t('auth.confirm_password')}</label>
				<input
					type="password"
					name="password2"
					id="password2"
					class="input w-full"
					autocomplete="new-password"
					aria-invalid={form?.message === 'settings.password_does_not_match' || undefined}
					required
				/>
			</div>

			{#if signupLegalRequired(legal)}
				<label class="field-toggle">
					<input
						type="checkbox"
						name="accept_terms"
						class="checkbox mt-0.5 checkbox-primary"
						required
					/>
					<span class="text-start leading-snug text-base-content">
						{$t('auth.agree_to_prefix')}
						{#if legal.terms_of_service_url}
							<a
								href={legal.terms_of_service_url}
								target="_blank"
								rel="noopener noreferrer"
								class="link link-primary">{$t('auth.terms_of_service')}</a
							>
						{/if}
						{#if legal.terms_of_service_url && legal.privacy_policy_url}
							{$t('auth.and')}
						{/if}
						{#if legal.privacy_policy_url}
							<a
								href={legal.privacy_policy_url}
								target="_blank"
								rel="noopener noreferrer"
								class="link link-primary">{$t('auth.privacy_policy')}</a
							>
						{/if}
					</span>
				</label>
			{/if}
		</AuthForm>

		{#snippet links()}
			<span class="text-base-content/70">
				{$t('auth.have_account')}
				<a href="/login" class="link link-primary">{$t('auth.login')}</a>
			</span>
		{/snippet}
	</AuthCard>
{/if}
