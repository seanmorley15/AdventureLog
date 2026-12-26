<!--
	The bar at the bottom of the main pages on phones and tablets: four sections and the + between
	them. `app.css` gives it its height as `--dock-h`, 0px wherever it isn't shown.
-->
<script lang="ts">
	import { beforeNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import type { Component } from 'svelte';
	import { t } from 'svelte-i18n';
	import BeenHereDialog from '#lib/components/locations/BeenHereDialog.svelte';
	import { sectionIcons } from '#lib/icons.js';
	import type { User } from '#lib/types.js';
	import AppDialog from './AppDialog.svelte';
	import CalendarCheck from '~icons/mdi/calendar-check-outline';
	import ChevronRight from '~icons/mdi/chevron-right';
	import MapMarkerPlus from '~icons/mdi/map-marker-plus';
	import Plus from '~icons/mdi/plus';

	let { user, pendingInviteCount = 0 }: { user: User; pendingInviteCount?: number } = $props();

	const home = { path: '/dashboard', icon: sectionIcons.home, label: 'navbar.home' };
	const locations = {
		path: '/locations',
		icon: sectionIcons.locations,
		label: 'locations.locations'
	};
	const collections = {
		path: '/collections',
		icon: sectionIcons.collections,
		label: 'navbar.collections'
	};
	const map = { path: '/map', icon: sectionIcons.map, label: 'navbar.map' };

	const rowClass =
		'flex w-full cursor-pointer items-center gap-3 rounded-box p-2 text-left hover:bg-base-200';
	const additions = [
		{
			href: '/locations?new=1',
			icon: MapMarkerPlus,
			label: 'navbar.add_location',
			hint: 'navbar.add_location_hint'
		},
		{
			href: '/collections?new=1',
			icon: sectionIcons.collections,
			label: 'collection.new_collection',
			hint: 'navbar.add_collection_hint'
		}
	];

	let adding = $state(false);
	let addingVisit = $state(false);
	beforeNavigate(() => {
		adding = addingVisit = false;
	});
</script>

{#snippet section(item: typeof home)}
	{@const current = page.url.pathname === item.path}
	{@const invites = item === collections && pendingInviteCount > 0}
	<a
		href={item.path}
		class={['min-w-0', current ? 'font-semibold text-primary' : 'text-base-content/80']}
		aria-current={current ? 'page' : undefined}
		aria-label={invites
			? `${$t(item.label)} (${pendingInviteCount} ${$t('invites.pending_invites')})`
			: undefined}
	>
		<span class="relative">
			<item.icon class="h-6 w-6" />
			{#if invites}
				<span
					class="absolute -top-0.5 -right-1 h-2.5 w-2.5 rounded-full bg-error ring-2 ring-base-100"
				></span>
			{/if}
		</span>
		<span class="dock-label max-w-full truncate">{$t(item.label)}</span>
	</a>
{/snippet}

{#snippet addition(Icon: Component<any>, label: string, hint: string)}
	<Icon class="icon-tile text-primary" />
	<span class="min-w-0 flex-1">
		<span class="block font-semibold">{$t(label)}</span>
		<span class="block text-sm text-base-content/70">{$t(hint)}</span>
	</span>
	<ChevronRight class="h-5 w-5 shrink-0 text-base-content/50" />
{/snippet}

<nav
	class="phone-dock dock z-30 hidden border-base-300 with-dock:flex"
	aria-label={$t('navbar.navigation')}
>
	{@render section(home)}
	{@render section(locations)}
	<button
		type="button"
		aria-label={$t('adventures.add')}
		aria-haspopup="dialog"
		onclick={() => (adding = true)}
	>
		<span class="rounded-full bg-primary p-2.5 text-primary-content shadow-md">
			<Plus class="h-6 w-6" />
		</span>
	</button>
	{@render section(collections)}
	{@render section(map)}
</nav>

{#if adding}
	<AppDialog size="sm" icon={Plus} title={$t('adventures.add')} onClose={() => (adding = false)}>
		<ul class="-mx-2 flex flex-col gap-1 pb-[env(safe-area-inset-bottom)]">
			<li>
				<button
					type="button"
					class={rowClass}
					onclick={() => {
						adding = false;
						addingVisit = true;
					}}
				>
					{@render addition(CalendarCheck, 'visits.been_here', 'navbar.add_visited_hint')}
				</button>
			</li>
			{#each additions as { href, icon: Icon, label, hint } (href)}
				<li>
					<a {href} class={rowClass}>{@render addition(Icon, label, hint)}</a>
				</li>
			{/each}
		</ul>
	</AppDialog>
{/if}

{#if addingVisit}
	<BeenHereDialog {user} onclose={() => (addingVisit = false)} />
{/if}
