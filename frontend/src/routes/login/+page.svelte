<script lang="ts">
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import AuthCard from '#lib/components/auth/AuthCard.svelte';
	import AuthForm from '#lib/components/auth/AuthForm.svelte';
	import { translateCode } from '#lib/translate-code.js';
	import GitHub from '~icons/mdi/github';
	import Login from '~icons/mdi/login';
	import OpenIdConnect from '~icons/mdi/openid';

	let { data } = $props();

	const form = $derived(page.form);
	// Which of the two was wrong is not said, so both are marked.
	const loginRefused = $derived(form?.message === 'auth.login_error' || undefined);

	const notice = $derived.by(() => {
		if (form?.email_verification_required) {
			return { tone: 'info', text: $t('auth.user_email_verification_required') } as const;
		}
		// The first time, the code is only asked for.
		if (form?.message === 'settings.mfa_required') {
			return { tone: 'info', text: $t('auth.totp_hint') } as const;
		}
		if (form?.message) {
			return {
				tone: 'error',
				text: translateCode($t, form.message, 'auth.login_error')
			} as const;
		}
		if (page.url.searchParams.has('reset')) {
			return { tone: 'success', text: $t('auth.password_changed') } as const;
		}
		return null;
	});
</script>

<svelte:head>
	<meta
		name="description"
		content="Login to your AdventureLog account to start logging your adventures!"
	/>
</svelte:head>

{#snippet providers()}
	<div class="space-y-2">
		{#each data.socialProviders as provider (provider.url)}
			<a href={provider.url} class="btn w-full btn-outline">
				{#if provider.provider === 'github'}
					<GitHub class="h-5 w-5" />
				{:else if provider.provider === 'openid_connect'}
					<OpenIdConnect class="h-5 w-5" />
				{/if}
				{$t('auth.continue_with', { values: { name: provider.name } })}
			</a>
		{/each}
	</div>
{/snippet}

<AuthCard title={$t('auth.login')} icon={Login} scene={data.scene} {notice}>
	{#if data.socialOnly}
		{@render providers()}
	{:else}
		<AuthForm submit={$t('auth.login')}>
			<div>
				<label class="field-label" for="username">{$t('auth.username_or_email')}</label>
				<input
					name="username"
					id="username"
					type="text"
					class="input w-full"
					autocomplete="username"
					autocapitalize="none"
					aria-invalid={loginRefused}
					required
				/>
			</div>
			<div>
				<label class="field-label" for="password">{$t('auth.password')}</label>
				<input
					type="password"
					name="password"
					id="password"
					class="input w-full"
					autocomplete="current-password"
					aria-invalid={loginRefused}
					required
				/>
			</div>
			{#if form?.mfa_required}
				<div>
					<label class="field-label" for="totp">{$t('auth.totp')}</label>
					<input
						type="text"
						name="totp"
						id="totp"
						autocomplete="one-time-code"
						class="input w-full"
						placeholder={$t('auth.totp_placeholder')}
						aria-invalid={form.message === 'settings.invalid_code' || undefined}
						{@attach (node) => node.focus()}
					/>
				</div>
			{/if}
		</AuthForm>
		{#if data.socialProviders.length > 0}
			<div class="divider text-sm">{$t('auth.or_3rd_party')}</div>
			{@render providers()}
		{/if}
	{/if}

	{#snippet links()}
		<a href="/signup" class="link link-primary">{$t('auth.create_account')}</a>
		{#if !data.socialOnly}
			<a href="/user/reset-password" class="link link-primary">{$t('auth.forgot_password')}</a>
		{/if}
	{/snippet}
</AuthCard>
