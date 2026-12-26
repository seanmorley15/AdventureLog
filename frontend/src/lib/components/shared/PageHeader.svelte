<script lang="ts" module>
	import type { Component } from 'svelte';

	export type HeaderStat = { label: string; value: number; icon: Component<any>; tone: string };
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		title: string;
		/** The browser tab's name, when it is not the title. */
		tabTitle?: string;
		icon?: Component<any>;
		/** Shown in place of the icon, e.g. a flag. */
		image?: string | null;
		/** The total. Each number is shown once: the others go in `stats`. */
		subtitle?: string;
		/** At the right edge on wide screens, after the total on others. */
		stats?: HeaderStat[];
		/** Behind the header, in place of the map lines. */
		backdrop?: Snippet;
		/** Buttons on the right, before the stats. */
		actions?: Snippet;
		/** One row of controls under the title: tabs or a search field. */
		children?: Snippet;
	}

	let {
		title,
		tabTitle = title,
		icon: Icon,
		image,
		subtitle,
		stats = [],
		backdrop,
		actions,
		children
	}: Props = $props();
</script>

<svelte:head>
	<title>{tabTitle} · AdventureLog</title>
</svelte:head>

<header
	class="relative border-b border-base-300 bg-base-100 px-4 py-2 sm:px-6 sm:py-4 lg:sticky lg:top-(--navbar-height) lg:z-20"
>
	{#if backdrop}{@render backdrop()}
	{:else}<div class="contours absolute inset-0" aria-hidden="true"></div>{/if}
	<div class="relative flex min-h-10 flex-wrap items-center gap-x-3 gap-y-2 sm:gap-x-4">
		{#if Icon}
			<div class="shrink-0 rounded-xl bg-primary/10 p-2 max-sm:hidden">
				{#if image}<img src={image} alt="" class="h-8 w-10 rounded-sm object-cover" />
				{:else}<Icon class="h-8 w-8 text-primary" />{/if}
			</div>
		{/if}
		<div class="min-w-0 flex-1">
			<h1 class="text-2xl font-bold text-primary wrap-anywhere sm:text-3xl">{title}</h1>
			{#if subtitle}
				<p class="text-sm text-base-content/70">
					{subtitle}{#each stats as stat (stat.label)}<span class="md:hidden">
							{' · '}{stat.value} {stat.label}</span
						>{/each}
				</p>
			{/if}
		</div>
		{#if stats.length > 0}
			<dl
				class="order-last flex divide-x divide-base-300 rounded-box border border-base-300 bg-base-100 max-md:hidden"
			>
				{#each stats as stat (stat.label)}
					<div class="flex items-center gap-4 px-4 py-1.5">
						<div class="flex flex-col-reverse">
							<dd class="text-xl leading-tight font-bold">{stat.value}</dd>
							<dt class="text-xs text-base-content/70">{stat.label}</dt>
						</div>
						<stat.icon class="h-6 w-6 {stat.tone}" />
					</div>
				{/each}
			</dl>
		{/if}
		{#if actions}<div class="flex shrink-0 items-center gap-2">{@render actions()}</div>{/if}
	</div>
	{#if children}<div class="relative mt-2 sm:mt-3">{@render children()}</div>{/if}
</header>
