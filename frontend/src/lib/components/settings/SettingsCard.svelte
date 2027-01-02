<!-- One group of settings: what it is, then the settings. -->
<script lang="ts">
	import type { Component, Snippet } from 'svelte';

	interface Props {
		title: string;
		description?: string;
		icon: Component<any>;
		tone?: 'primary' | 'error';
		/** A link can name it. */
		id?: string;
		children: Snippet;
	}

	let { title, description, icon: Icon, tone = 'primary', id, children }: Props = $props();
</script>

<section
	{id}
	class={[
		'scroll-mt-40 rounded-box border bg-base-100 p-4 shadow-sm sm:p-6',
		tone === 'error' ? 'border-error/30' : 'border-base-300'
	]}
>
	<div class="mb-4 flex items-center gap-4">
		<div
			class={[
				'shrink-0 rounded-xl p-2 max-sm:hidden',
				tone === 'error' ? 'bg-error/10 text-error' : 'bg-primary/10 text-primary'
			]}
		>
			<Icon class="h-6 w-6" />
		</div>
		<div class="min-w-0">
			<h2 class="text-xl font-bold">{title}</h2>
			{#if description}<p class="text-sm text-base-content/70">{description}</p>{/if}
		</div>
	</div>
	{@render children()}
</section>
