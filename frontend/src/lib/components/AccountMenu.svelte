<script lang="ts">
	import { t, locale, locales } from 'svelte-i18n';
	import { themes } from '#lib';
	import { languageNames } from '#lib/i18n-locales.js';
	import { sectionIcons } from '#lib/icons.js';
	import { addToast } from '#lib/toasts.js';
	import UserAvatar from '#lib/components/UserAvatar.svelte';
	import Menu from './shared/Menu.svelte';
	import AboutModal from './AboutModal.svelte';

	import Account from '~icons/mdi/account';
	import Settings from '~icons/mdi/cog';
	import CreditCard from '~icons/mdi/credit-card';
	import Theme from '~icons/mdi/palette';
	import Language from '~icons/mdi/translate';
	import Documentation from '~icons/mdi/book-open-variant';
	import Discord from '~icons/mdi/chat';
	import Information from '~icons/mdi/information-outline';
	import Heart from '~icons/mdi/heart-outline';
	import Shield from '~icons/mdi/shield-account';
	import Logout from '~icons/mdi/logout';
	import Cog from '~icons/mdi/cog-outline';

	interface Props {
		/** Null for a signed-out visitor, who gets language, theme and help only. */
		user: any;
		cloudMode?: boolean;
		/** False when the subscription ran out: only billing and the account remain. */
		fullNav?: boolean;
	}

	let { user, cloudMode = false, fullNav = true }: Props = $props();

	const displayName = $derived(
		user?.first_name
			? `${user.first_name} ${user.last_name || ''}`.trim()
			: user?.username || 'User'
	);

	const SYSTEM = 'system';
	let theme = $state(
		(typeof document !== 'undefined' && document.documentElement.getAttribute('data-theme')) ||
			SYSTEM
	);
	let aboutOpen = $state(false);

	// Applied at once and remembered by the server, without leaving the page.
	async function changeTheme() {
		const chosen = theme;
		if (chosen === SYSTEM) document.documentElement.removeAttribute('data-theme');
		else document.documentElement.setAttribute('data-theme', chosen);
		const res = await fetch(`/?/setTheme&theme=${chosen}`, {
			method: 'POST',
			body: new FormData()
		}).catch(() => null);
		if (!res?.ok) addToast('error', $t('navbar.theme_not_saved'));
	}

	function changeLanguage(event: Event) {
		const chosen = (event.currentTarget as HTMLSelectElement).value;
		document.cookie = `locale=${chosen}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
		locale.set(chosen);
		window.location.reload();
	}

	const help = [
		{ href: 'https://adventurelog.app', icon: Documentation, label: 'navbar.documentation' },
		{ href: 'https://discord.gg/wRbQ9Egr8C', icon: Discord, label: 'navbar.discord' },
		{ href: 'https://seanmorley.com/sponsor', icon: Heart, label: 'navbar.support' }
	];
	const iconClass = 'h-5 w-5 shrink-0 text-base-content/70';
</script>

{#if aboutOpen}
	<AboutModal on:close={() => (aboutOpen = false)} />
{/if}

{#if user}
	<form id="logout-form" method="post" action="/?/logout" hidden></form>
{/if}

<Menu
	label={$t(user ? 'navbar.account_menu' : 'navbar.language_and_theme')}
	triggerClass={user ? 'btn btn-ghost btn-circle p-0' : 'btn btn-ghost btn-square'}
>
	{#snippet trigger()}
		{#if user}
			<UserAvatar {user} alt="" className="w-9 h-9 rounded-full" textClass="text-sm" />
		{:else}
			<Cog class="h-5 w-5" />
		{/if}
	{/snippet}
	{#snippet children({ close })}
		{#if user}
			<li>
				<a href="/profile/{user.username}">
					<Account class={iconClass} />
					<span class="min-w-0">
						<span class="block truncate font-semibold">{displayName}</span>
						<span class="block text-xs text-base-content/70">{$t('navbar.view_profile')}</span>
					</span>
				</a>
			</li>
			<li>
				<a href="/settings"><Settings class={iconClass} />{$t('navbar.settings')}</a>
			</li>
			{#if fullNav}
				<li>
					<a href="/users">
						<sectionIcons.people class={iconClass} />{$t('navbar.find_people')}
					</a>
				</li>
			{/if}
			{#if cloudMode}
				<li>
					<a href="/subscribe"><CreditCard class={iconClass} />{$t('navbar.billing')}</a>
				</li>
			{/if}
			<div class="divider my-1"></div>
		{/if}

		<div class="space-y-1 px-3 py-1 text-sm">
			<label class="flex items-center gap-2">
				<Theme class={iconClass} />
				<span class="flex-1">{$t('navbar.theme_selection')}</span>
				<select class="select select-sm w-30" bind:value={theme} onchange={changeTheme}>
					<option value={SYSTEM}>{$t('navbar.themes.system')}</option>
					{#each themes as option (option.name)}
						<option value={option.name}>{$t(`navbar.themes.${option.name}`)}</option>
					{/each}
				</select>
			</label>
			<label class="flex items-center gap-2">
				<Language class={iconClass} />
				<span class="flex-1">{$t('navbar.language_selection')}</span>
				<select class="select select-sm w-30" value={$locale} onchange={changeLanguage}>
					{#each $locales as code (code)}
						<option value={code}>{languageNames[code] ?? code}</option>
					{/each}
				</select>
			</label>
		</div>
		<div class="divider my-1"></div>

		{#each help as item (item.href)}
			<li>
				<a href={item.href} target="_blank" rel="noopener noreferrer">
					<item.icon class={iconClass} />{$t(item.label)}
				</a>
			</li>
		{/each}
		<li>
			<button
				type="button"
				onclick={() => {
					close();
					aboutOpen = true;
				}}
			>
				<Information class={iconClass} />{$t('navbar.about')}
			</button>
		</li>

		{#if user}
			<div class="divider my-1"></div>
			{#if user.is_staff}
				<li>
					<!-- Django serves /admin, so leave SvelteKit's router: a client-side
					     navigation finds no page and shows a 404 (#1376). -->
					<a href="/admin" data-sveltekit-reload>
						<Shield class={iconClass} />{$t('navbar.admin_panel')}
					</a>
				</li>
			{/if}
			<li>
				<!-- Directly in the item, not in the form: the menu's hover style only reaches children. -->
				<button type="submit" form="logout-form">
					<Logout class={iconClass} />{$t('navbar.logout')}
				</button>
			</li>
		{/if}
	{/snippet}
</Menu>
