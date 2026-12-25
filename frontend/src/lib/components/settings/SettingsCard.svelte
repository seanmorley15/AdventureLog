<script lang="ts">
	interface Props {
		padding?: string;
		className?: string;
		id?: string | undefined;
		children?: import('svelte').Snippet;
	}

	let { padding = 'p-8', className = '', id = undefined, children }: Props = $props();
</script>

<div {id} class="rounded-box border border-base-300 bg-base-100 shadow-sm {padding} {className}">
	{@render children?.()}
</div>
