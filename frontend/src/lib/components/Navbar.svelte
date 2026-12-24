<script lang="ts">
	import { run } from 'svelte/legacy';

	import { goto } from '$app/navigation';
	import { openCommandPalette } from '#lib/search/palette.js';

	import DotsHorizontal from '~icons/mdi/dots-horizontal';
	import Calendar from '~icons/mdi/calendar';
	import AboutModal from './AboutModal.svelte';
	import AccountMultiple from '~icons/mdi/account-multiple';
	import MapMarker from '~icons/mdi/map-marker';
	import FormatListBulletedSquare from '~icons/mdi/format-list-bulleted-square';
	import Earth from '~icons/mdi/earth';
	import Magnify from '~icons/mdi/magnify';
	import Map from '~icons/mdi/map';
	import Menu from '~icons/mdi/menu';
	import Avatar from './Avatar.svelte';
	import CommentInbox from './CommentInbox.svelte';
	import { page } from '$app/state';
	import { t, locale, locales } from 'svelte-i18n';
	import { themes } from '#lib';
	import { enhance, type SubmitFunction } from '$app/forms';
	import { onMount } from 'svelte';
	import { shouldFlipDropdownUp } from '#lib/utils/flipDropdown.js';

	interface Props {
		data: any;
	}

	let { data }: Props = $props();
	let theme = $state('');
	let query: string = $state('');
	let isAboutModalOpen: boolean = $state(false);
	let isMac = $state(false);
	let settingsOpen = $state(false);
	let settingsOpenUpward = $state(false);
	let settingsMenuEl: HTMLDivElement | undefined = $state();

	run(() => {
		if (page.url.pathname === '/search') {
			query = page.url.searchParams.get('q') || page.url.searchParams.get('query') || '';
		}
	});

	let modifierHint = $derived(isMac ? '⌘K' : 'Ctrl+K');

	function openSearch(initialQuery = '') {
		openCommandPalette(initialQuery || query);
	}

	// Event listener for opening search palette
	function handleKeydown(event: KeyboardEvent) {
		if (
			event.key === '/' &&
			!['INPUT', 'TEXTAREA'].includes((event.target as HTMLElement)?.tagName) &&
			showFullNav
		) {
			event.preventDefault();
			openSearch();
		}
	}

	onMount(() => {
		isMac = /Mac|iPhone|iPad/.test(navigator.platform);
		document.addEventListener('keydown', handleKeydown);
		// @ts-ignore
		theme = document.documentElement.getAttribute('data-theme');

		return () => {
			document.removeEventListener('keydown', handleKeydown);
		};
	});

	let languages: { [key: string]: string } = {
		en: 'English',
		de: 'Deutsch',
		es: 'Español',
		fr: 'Français',
		it: 'Italiano',
		nl: 'Nederlands',
		sv: 'Svenska',
		zh: '中文',
		pl: 'Polski',
		ko: '한국어',
		no: 'Norsk',
		ru: 'Русский',
		ja: '日本語',
		ar: 'العربية',
		pt: 'Português',
		'pt-br': 'Português (Brasil)',
		ro: 'Română',
		sk: 'Slovenský',
		tr: 'Türkçe',
		uk: 'Українська',
		hu: 'Magyar',
		ca: 'Català',
		cs: 'Čeština',
		ta: 'தமிழ்',
		sq: 'Shqip',
		id: 'Bahasa Indonesia',
		gsw: 'Alemannisch',
		lb: 'Lëtzebuergesch'
	};

	const submitLocaleChange = (event: Event) => {
		const select = event.target as HTMLSelectElement;
		const newLocale = select.value;
		document.cookie = `locale=${newLocale}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
		locale.set(newLocale);
		window.location.reload();
	};

	const submitThemeChange = (event: Event) => {
		// @ts-ignore
		const theme = event.target.value;
		// @ts-ignore
		const themeForm = event.target.parentNode;
		themeForm.action = `/?/setTheme&theme=${theme}`;
		themeForm.submit();
	};

	const submitUpdateTheme: SubmitFunction = ({ action }) => {
		const nextTheme = action.searchParams.get('theme');
		if (nextTheme) {
			document.documentElement.setAttribute('data-theme', nextTheme);
		}
	};

	function toggleSettingsMenu(event: MouseEvent) {
		event.stopPropagation();
		if (!settingsOpen) {
			settingsOpenUpward = shouldFlipDropdownUp(settingsMenuEl);
		}
		settingsOpen = !settingsOpen;
	}

	function closeSettingsMenu(event: MouseEvent) {
		if (!settingsOpen) return;
		if (settingsMenuEl?.contains(event.target as Node)) return;
		settingsOpen = false;
	}

	function handleSettingsKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape') settingsOpen = false;
	}

	function openAbout() {
		settingsOpen = false;
		isAboutModalOpen = true;
	}

	// The hamburger is a focus-based dropdown, so a second tap would leave it open (focus stays
	// on the button). Remember whether it was open when the tap started, and close it on click.
	let mobileMenuEl: HTMLDivElement | undefined = $state();
	let mobileMenuWasOpen = false;

	function rememberMobileMenuState() {
		mobileMenuWasOpen = !!mobileMenuEl?.contains(document.activeElement);
	}

	function toggleMobileMenu(event: MouseEvent) {
		if (mobileMenuWasOpen) (event.currentTarget as HTMLElement).blur();
	}

	// The same for the keyboard: Enter or Space on the focused button closes an open menu.
	function toggleMobileMenuKey(event: KeyboardEvent) {
		if (event.key !== 'Enter' && event.key !== ' ') return;
		event.preventDefault();
		if (mobileMenuEl?.contains(document.activeElement)) (event.currentTarget as HTMLElement).blur();
		else (event.currentTarget as HTMLElement).focus();
	}

	// A section is active on its own page and on every page below it.
	function isActivePath(path: string) {
		return page.url.pathname === path || page.url.pathname.startsWith(`${path}/`);
	}

	// Navigation items for better organization
	const navigationItems = [
		{ path: '/locations', icon: MapMarker, label: 'locations.locations' },
		{ path: '/collections', icon: FormatListBulletedSquare, label: 'navbar.collections' },
		{ path: '/worldtravel', icon: Earth, label: 'navbar.worldtravel' },
		{ path: '/map', icon: Map, label: 'navbar.map' },
		{ path: '/calendar', icon: Calendar, label: 'navbar.calendar' },
		{ path: '/users', icon: AccountMultiple, label: 'navbar.users' }
	];

	const msPerDay = 1000 * 60 * 60 * 24;
	let subscription = $derived(data?.subscription);
	let cloudMode = $derived(data?.cloudMode);
	let hasAccess = $derived(data?.hasAccess ?? true);
	let trialEndsAt = $derived(
		subscription?.trial_ends_at ? new Date(subscription.trial_ends_at) : null
	);
	let daysRemaining = $derived(
		trialEndsAt ? Math.max(0, Math.ceil((trialEndsAt.getTime() - Date.now()) / msPerDay)) : null
	);
	let isTrial = $derived(subscription?.status === 'trial');
	let hasScheduledSubscription = $derived(Boolean(subscription?.stripe_subscription_id));
	let showTrialCta = $derived(isTrial && !hasScheduledSubscription);
	let showExpiredCta = $derived(!hasAccess);
	let showFullNav = $derived(data?.user && (!cloudMode || hasAccess));
	let pendingInviteCount = $derived(data?.pendingInviteCount ?? 0);
</script>

<svelte:window onclick={closeSettingsMenu} onkeydown={handleSettingsKeydown} />

{#if isAboutModalOpen}
	<AboutModal on:close={() => (isAboutModalOpen = false)} />
{/if}

<div class="navbar bg-base-100/95 backdrop-blur-lg border-b border-base-300 top-0 z-[999] relative">
	<div class="navbar-start">
		<!-- Mobile Menu -->
		<div class="dropdown z-[999]" bind:this={mobileMenuEl}>
			<div
				tabindex="0"
				role="button"
				aria-label={$t('navbar.navigation')}
				class="btn btn-ghost btn-square lg:hidden"
				onpointerdown={rememberMobileMenuState}
				onclick={toggleMobileMenu}
				onkeydown={toggleMobileMenuKey}
			>
				<Menu class="h-5 w-5" />
			</div>
			<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
			<ul
				tabindex="-1"
				class="menu dropdown-content mt-3 z-[999] p-4 shadow-2xl bg-base-100 border border-base-300 rounded-2xl gap-2 w-80 max-h-[80vh] overflow-y-auto"
			>
				{#if data.user}
					<!-- Navigation Items -->
					<div class="mb-4">
						<h3
							class="text-sm font-semibold text-base-content/60 uppercase tracking-wide mb-2 px-2"
						>
							{$t('navbar.navigation')}
						</h3>
						{#each navigationItems as item}
							<li>
								<a
									href={item.path}
									class="btn btn-ghost justify-start gap-3 w-full text-left rounded-xl"
									class:btn-active={isActivePath(item.path)}
									aria-current={isActivePath(item.path) ? 'page' : undefined}
									title={item.path === '/collections' && pendingInviteCount > 0
										? `${$t(item.label)} (${pendingInviteCount} ${$t('invites.pending_invites')})`
										: undefined}
								>
									<span class="relative inline-flex shrink-0">
										<item.icon class="w-5 h-5" />
										{#if item.path === '/collections' && pendingInviteCount > 0}
											<span
												class="absolute top-0 right-0 h-2 w-2 translate-x-1/3 -translate-y-1/3 rounded-full bg-error ring-2 ring-base-100"
												aria-hidden="true"
											></span>
										{/if}
									</span>
									{$t(item.label)}
								</a>
							</li>
						{/each}
					</div>

					<div class="divider my-2"></div>

					<!-- Search Section -->
					<div class="mb-4">
						<h3
							class="text-sm font-semibold text-base-content/60 uppercase tracking-wide mb-2 px-2"
						>
							{$t('navbar.search')}
						</h3>
						<button
							type="button"
							class="btn btn-outline w-full justify-start gap-2"
							onclick={() => openSearch()}
						>
							<Magnify class="h-4 w-4 opacity-70" />
							{$t('search.open_palette')}
						</button>
					</div>
				{:else}
					<!-- Auth Buttons -->
					<div class="space-y-2">
						<li>
							<button class="btn btn-primary w-full" onclick={() => goto('/login')}>
								{$t('auth.login')}
							</button>
						</li>
						<li>
							<button class="btn btn-outline w-full" onclick={() => goto('/signup')}>
								{$t('auth.signup')}
							</button>
						</li>
					</div>
				{/if}
			</ul>
		</div>

		<!-- Logo -->
		<a class="btn btn-ghost hover:bg-transparent p-2 text-2xl font-bold tracking-tight" href="/">
			<div class="flex items-center gap-3">
				<img src="/favicon.png" alt="AdventureLog" class="w-10 h-10" />
				<span class="hidden sm:inline mb-1"> AdventureLog </span>
			</div>
		</a>
	</div>

	<!-- Desktop Navigation -->
	<div class="navbar-center hidden lg:flex">
		{#if showFullNav}
			<ul class="menu menu-horizontal gap-1">
				{#each navigationItems as item}
					<li>
						<a
							href={item.path}
							class="btn btn-ghost gap-2 rounded-xl transition-all duration-200 hover:bg-base-200"
							class:bg-primary-10={isActivePath(item.path)}
							class:text-primary={isActivePath(item.path)}
							aria-label={$t(item.label)}
							aria-current={isActivePath(item.path) ? 'page' : undefined}
							title={item.path === '/collections' && pendingInviteCount > 0
								? `${$t(item.label)} (${pendingInviteCount} ${$t('invites.pending_invites')})`
								: undefined}
						>
							<span class="relative inline-flex shrink-0">
								<item.icon class="w-4 h-4" />
								{#if item.path === '/collections' && pendingInviteCount > 0}
									<span
										class="absolute top-0 right-0 h-2 w-2 translate-x-1/3 -translate-y-1/3 rounded-full bg-error ring-2 ring-base-100"
										aria-hidden="true"
									></span>
								{/if}
							</span>
							<span class="hidden xl:inline">{$t(item.label)}</span>
						</a>
					</li>
				{/each}
			</ul>
		{/if}
	</div>

	<div class="navbar-end gap-3">
		<!-- Desktop Search -->
		{#if showFullNav}
			<button
				type="button"
				class="hidden lg:flex input input-sm items-center gap-2 w-64 xl:w-48 2xl:w-64 text-left"
				onclick={() => openSearch()}
			>
				<Magnify class="w-4 h-4 opacity-60 shrink-0" />
				<span class="grow text-base-content/50 truncate">
					{query || $t('navbar.search')}
				</span>
				<kbd class="kbd kbd-xs opacity-60">{modifierHint}</kbd>
			</button>
		{/if}

		{#if data.user && cloudMode && subscription}
			{#if showExpiredCta}
				<a href="/subscribe" class="btn btn-warning btn-sm">{$t('navbar.access_paused')}</a>
			{:else if showTrialCta}
				<a href="/subscribe" class="btn btn-primary btn-sm">
					{$t('navbar.trial_days_left', { values: { days: daysRemaining ?? 0 } })}
				</a>
			{/if}
		{/if}

		<!-- Auth Buttons (Desktop) -->
		{#if !data.user}
			<div class="hidden lg:flex gap-2">
				<button class="btn btn-primary btn-sm" onclick={() => goto('/login')}>
					{$t('auth.login')}
				</button>
				<button class="btn btn-neutral btn-sm" onclick={() => goto('/signup')}>
					{$t('auth.signup')}
				</button>
			</div>
		{/if}

		<!-- New comments on the collections you belong to -->
		{#if data.user}
			<CommentInbox
				initialCommentUnread={data?.unreadCommentCount ?? 0}
				initialNotificationUnread={data?.unreadNotificationCount ?? 0}
			/>
		{/if}

		<!-- User Avatar -->
		{#if data.user}
			<Avatar user={data.user} cloudMode={data.cloudMode} />
		{/if}

		<!-- Settings -->
		<div
			bind:this={settingsMenuEl}
			class="dropdown dropdown-end z-[999]"
			class:dropdown-open={settingsOpen}
			class:dropdown-close={!settingsOpen}
			class:dropdown-top={settingsOpenUpward}
			class:dropdown-bottom={!settingsOpenUpward}
		>
			<button
				type="button"
				class="btn btn-neutral-300 btn-sm btn-square"
				aria-label={$t('navbar.settings')}
				aria-haspopup="menu"
				aria-expanded={settingsOpen}
				onclick={toggleSettingsMenu}
			>
				<DotsHorizontal class="w-5 h-5" />
			</button>
			<ul
				class="dropdown-content bg-base-100 border border-base-300 shadow-2xl z-[999] menu p-4 rounded-2xl w-80"
				role="menu"
			>
				<!-- Quick Actions -->
				<div class="space-y-2 mb-4">
					<button class="btn btn-ghost w-full justify-start gap-3" onclick={openAbout}
						>{$t('navbar.about')}</button
					>

					<button
						class="btn btn-ghost w-full justify-start gap-3"
						onclick={() => (window.location.href = 'https://adventurelog.app')}
						>{$t('navbar.documentation')}</button
					>

					<button
						class="btn btn-ghost w-full justify-start gap-3"
						onclick={() => (window.location.href = 'https://discord.gg/wRbQ9Egr8C')}>Discord</button
					>

					<button
						class="btn btn-ghost w-full justify-start gap-3"
						onclick={() => (window.location.href = 'https://seanmorley.com/sponsor')}
						>{$t('navbar.support')} 💖</button
					>
				</div>

				<div class="divider my-3"></div>

				<!-- Language Selection -->
				<div class="mb-4">
					<h3 class="font-semibold text-sm text-base-content/70 mb-3 flex items-center gap-2">
						<Earth class="w-4 h-4" />
						{$t('navbar.language_selection')}
					</h3>
					<form method="POST" use:enhance>
						<select
							class="select select-sm w-full bg-base-100"
							onchange={submitLocaleChange}
							bind:value={$locale}
							onmousedown={(e) => e.stopPropagation()}
						>
							{#each $locales as loc (loc)}
								<option value={loc}>{languages[loc]}</option>
							{/each}
						</select>
						<input type="hidden" name="locale" value={$locale} />
					</form>
				</div>

				<!-- Theme Selection -->
				<div>
					<h3 class="font-semibold text-sm text-base-content/70 mb-3">
						{$t('navbar.theme_selection')}
					</h3>
					<form method="POST" use:enhance={submitUpdateTheme}>
						<select
							class="select select-sm w-full bg-base-100"
							bind:value={theme}
							onchange={submitThemeChange}
							onmousedown={(e) => e.stopPropagation()}
						>
							{#each themes as themeOption}
								<option value={themeOption.name}>
									{$t(`navbar.themes.${themeOption.name}`)}
								</option>
							{/each}
						</select>
					</form>
				</div>
			</ul>
		</div>
	</div>
</div>
