<script lang="ts">
	import type { Component, Snippet } from 'svelte';

	interface Props {
		title: string;
		icon: Component<any>;
		children: Snippet;
	}

	let { title, icon: Icon, children }: Props = $props();
</script>

<!-- One group in the filter panel, set apart by a line. -->
<section class="border-b border-base-300 pb-5 last:border-0 last:pb-0">
	<h3 class="mb-3 flex items-center gap-2 text-base font-bold">
		<Icon class="h-5 w-5 text-primary" />
		{title}
	</h3>
	<div class="space-y-3">{@render children()}</div>
</section>
