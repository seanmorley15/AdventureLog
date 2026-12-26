<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { HTMLAnchorAttributes } from 'svelte/elements';
	import type { SearchEntry } from './entries.js';

	interface Props extends HTMLAnchorAttributes {
		entry: SearchEntry;
		selected?: boolean;
		/** Every row is of the same kind already. */
		hideKind?: boolean;
	}

	let { entry, selected = false, hideKind = false, ...rest }: Props = $props();
</script>

<a
	href={entry.url}
	class={[
		'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 transition-colors',
		selected ? 'bg-primary/10' : 'hover:bg-base-200'
	]}
	{...rest}
>
	<span
		class={[
			'flex h-10 w-10 shrink-0 items-center justify-center rounded-xl',
			entry.emoji ? 'bg-base-200 text-2xl' : 'bg-primary/10 text-primary'
		]}
		aria-hidden="true"
	>
		{#if entry.emoji}{entry.emoji}{:else}<entry.icon class="h-5 w-5" />{/if}
	</span>
	<span class="min-w-0 flex-1">
		<span class="flex min-w-0 items-center gap-2">
			<span class="truncate font-medium">{entry.title}</span>
			{#if entry.kind && !hideKind}
				<span class="badge shrink-0 badge-ghost badge-sm">{$t(entry.kind)}</span>
			{/if}
			{#if entry.visited}
				<span class="badge shrink-0 badge-sm badge-success">{$t('search.visited')}</span>
			{/if}
			{#if entry.shared}
				<span class="badge shrink-0 badge-sm badge-info">{$t('search.shared')}</span>
			{/if}
		</span>
		{#if entry.subtitle}
			<span class="block truncate text-sm text-base-content/70">{entry.subtitle}</span>
		{/if}
	</span>
</a>
