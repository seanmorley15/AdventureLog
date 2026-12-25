<script lang="ts">
	interface Props {
		label: string;
		options: { value: string; label: string }[];
		value: string;
		onChange: (value: any) => void;
	}

	let { label, options, value, onChange }: Props = $props();
</script>

<!-- One choice out of two or three short ones. -->
<div class="join w-full" role="group" aria-label={label}>
	{#each options as option (option.value)}
		<button
			type="button"
			aria-pressed={value === option.value}
			class={[
				'btn join-item btn-sm h-auto min-h-(--size) flex-1 px-2 py-1',
				value === option.value && 'btn-primary'
			]}
			onclick={() => onChange(option.value)}
		>
			{option.label}
		</button>
	{/each}
</div>
