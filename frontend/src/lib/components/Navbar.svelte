<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { openCommandPalette } from '#lib/search/palette.svelte.js';
	import { sectionIcons } from '#lib/icons.js';
	import AccountMenu from './AccountMenu.svelte';
	import CommentInbox from './CommentInbox.svelte';
	import MenuPanel from './shared/Menu.svelte';
	import Magnify from '~icons/mdi/magnify';
	import MenuIcon from '~icons/mdi/menu';

	interface Props {
		data: any;
	}

	let { data }: Props = $props();
	let isMac = $state(false);

	// On the search page the palette starts from the search that is shown.
	const query = $derived(
		page.url.pathname === '/search'
			? page.url.searchParams.get('q') || page.url.searchParams.get('query') || ''
			: ''
	);
	const modifierHint = $derived(isMac ? '⌘K' : 'Ctrl+K');

	function openSearch() {
		openCommandPalette(query);
	}

	function handleKeydown(event: KeyboardEvent) {
		if (
			event.key === '/' &&
			!['INPUT', 'TEXTAREA', 'SELECT'].includes((event.target as HTMLElement)?.tagName) &&
			showFullNav
		) {
			event.preventDefault();
			openSearch();
		}
	}

	onMount(() => {
		isMac = /Mac|iPhone|iPad/.test(navigator.platform);
	});

	// A section is active on its own page and on every page below it.
	function isActivePath(path: string) {
		return page.url.pathname === path || page.url.pathname.startsWith(`${path}/`);
	}

	const navigationItems = [
		{ path: '/dashboard', icon: sectionIcons.home, label: 'navbar.home' },
		{ path: '/locations', icon: sectionIcons.locations, label: 'locations.locations' },
		{ path: '/collections', icon: sectionIcons.collections, label: 'navbar.collections' },
		{ path: '/worldtravel', icon: sectionIcons.worldtravel, label: 'navbar.worldtravel' },
		{ path: '/map', icon: sectionIcons.map, label: 'navbar.map' },
		{ path: '/calendar', icon: sectionIcons.calendar, label: 'navbar.calendar' }
	];
	type NavigationItem = (typeof navigationItems)[number];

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

	function itemTitle(item: NavigationItem) {
		return item.path === '/collections' && pendingInviteCount > 0
			? `${$t(item.label)} (${pendingInviteCount} ${$t('invites.pending_invites')})`
			: $t(item.label);
	}
</script>

<svelte:window onkeydown={handleKeydown} />

{#snippet itemIcon(item: NavigationItem)}
	<span class="relative inline-flex shrink-0">
		<item.icon class="h-5 w-5" />
		{#if item.path === '/collections' && pendingInviteCount > 0}
			<span
				class="absolute top-0 end-0 h-2 w-2 translate-x-1/3 rtl:-translate-x-1/3 -translate-y-1/3 rounded-full bg-error ring-2 ring-base-100"
				aria-hidden="true"
			></span>
		{/if}
	</span>
{/snippet}

<!-- An open menu can only be as high as the navbar, so the navbar goes above the page's own layers. -->
<header
	class="sticky top-0 z-40 has-[.dropdown-open]:z-[1000] flex h-(--navbar-height) items-center gap-1 border-b border-base-300 bg-base-100/95 px-2 backdrop-blur-lg sm:gap-2 sm:px-4"
>
	{#if showFullNav}
		<div class="lg:hidden">
			<MenuPanel label={$t('navbar.navigation')} triggerClass="btn btn-ghost btn-square" alignStart>
				{#snippet trigger()}<MenuIcon class="h-5 w-5" />{/snippet}
				{#snippet children({ close })}
					{#each navigationItems as item, index (item.path)}
						<li>
							<a
								href={item.path}
								class={[
									'py-2.5 text-base',
									isActivePath(item.path) && 'bg-base-200 font-semibold text-base-content'
								]}
								aria-current={isActivePath(item.path) ? 'page' : undefined}
								title={itemTitle(item)}
							>
								{@render itemIcon(item)}
								{$t(item.label)}
							</a>
						</li>
						{#if index === 0}
							<li>
								<button
									type="button"
									class="py-2.5 text-base"
									onclick={() => {
										close();
										openSearch();
									}}
								>
									<Magnify class="h-5 w-5" />
									{$t('navbar.search')}
								</button>
							</li>
						{/if}
					{/each}
				{/snippet}
			</MenuPanel>
		</div>
	{/if}

	<a class="flex shrink-0 items-center gap-2 rounded-field" href="/" aria-label="AdventureLog">
		<img src="/favicon.png" alt="" class="h-10 w-10" />
		<span
			class={[
				'text-xl font-bold tracking-tight',
				data.user && 'hidden sm:inline',
				showFullNav && 'lg:hidden xl:inline'
			]}
		>
			AdventureLog
		</span>
	</a>

	{#if showFullNav}
		<nav class="mx-auto hidden lg:block" aria-label={$t('navbar.navigation')}>
			<ul class="flex items-center gap-1 2xl:gap-2">
				{#each navigationItems as item (item.path)}
					<li>
						<a
							href={item.path}
							class="btn btn-ghost gap-2 px-3"
							aria-label={itemTitle(item)}
							aria-current={isActivePath(item.path) ? 'page' : undefined}
							title={itemTitle(item)}
						>
							{@render itemIcon(item)}
							<span class="hidden min-[1440px]:inline">{$t(item.label)}</span>
						</a>
					</li>
				{/each}
			</ul>
		</nav>
	{/if}

	<!-- With the links in the middle, they do the pushing. -->
	<div class={['ms-auto flex shrink-0 items-center gap-1 sm:gap-2', showFullNav && 'lg:ms-0']}>
		{#if showFullNav}
			<button
				type="button"
				class="btn btn-ghost btn-square 2xl:hidden"
				aria-label={$t('navbar.search')}
				title="{$t('navbar.search')} ({modifierHint})"
				onclick={openSearch}
			>
				<Magnify class="h-5 w-5" />
			</button>
			<button
				type="button"
				class="input hidden w-52 cursor-pointer items-center gap-2 text-start 2xl:flex"
				onclick={openSearch}
			>
				<Magnify class="h-4 w-4 shrink-0 text-base-content/70" />
				<span class="grow truncate text-base-content/70">{query || $t('navbar.search')}</span>
				<kbd class="kbd kbd-xs text-base-content/70">{modifierHint}</kbd>
			</button>
		{/if}

		{#if data.user && cloudMode && subscription}
			{#if showExpiredCta}
				<a href="/subscribe" class="btn btn-primary btn-sm">{$t('navbar.access_paused')}</a>
			{:else if showTrialCta}
				<a href="/subscribe" class="btn btn-primary btn-sm">
					{$t('navbar.trial_days_left', { values: { days: daysRemaining ?? 0 } })}
				</a>
			{/if}
		{/if}

		{#if data.user}
			<CommentInbox
				initialCommentUnread={data?.unreadCommentCount ?? 0}
				initialNotificationUnread={data?.unreadNotificationCount ?? 0}
			/>
		{:else}
			<a class="btn btn-primary btn-sm" href="/login">{$t('auth.login')}</a>
			<!-- On a phone the login page leads to it. -->
			<a class="btn btn-outline btn-sm hidden sm:inline-flex" href="/signup">{$t('auth.signup')}</a>
		{/if}

		<AccountMenu user={data.user} cloudMode={data.cloudMode} fullNav={Boolean(showFullNav)} />
	</div>
</header>
