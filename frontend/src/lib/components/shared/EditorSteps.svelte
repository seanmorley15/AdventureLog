<!-- Where you are in adding something: numbered steps, done ones ticked. Goes in a dialog's toolbar. -->
<script lang="ts">
	import { tick } from 'svelte';
	import Check from '~icons/mdi/check';

	interface Props {
		steps: { id: string; label: string; disabled?: boolean }[];
		value: string;
		onChange: (id: string) => void;
	}

	let { steps, value, onChange }: Props = $props();
	const at = $derived(steps.findIndex((step) => step.id === value));

	let list: HTMLOListElement | undefined = $state();

	// The button that led here is gone with its step: the keyboard goes on from the new step's name.
	$effect(() => {
		void value;
		void tick().then(() => {
			if (document.activeElement === document.body)
				list?.querySelector<HTMLElement>('[aria-current="step"]')?.focus();
		});
	});
</script>

<ol bind:this={list} class="flex items-center gap-1.5 sm:gap-3">
	{#each steps as step, index (step.id)}
		<li class={['flex min-w-0 items-center gap-1.5 sm:gap-3', index > 0 && 'flex-auto']}>
			{#if index > 0}
				<span
					class={['h-0.5 min-w-2 flex-1 rounded-full', index <= at ? 'bg-primary' : 'bg-base-300']}
				></span>
			{/if}
			<button
				type="button"
				class={[
					'flex items-center gap-1.5 rounded-full text-xs disabled:cursor-default sm:gap-2 sm:text-sm',
					index === at ? 'font-semibold' : 'text-base-content/70 enabled:hover:text-base-content'
				]}
				aria-current={index === at ? 'step' : undefined}
				disabled={step.disabled}
				onclick={() => onChange(step.id)}
			>
				<span
					class={[
						'grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold',
						index === at
							? 'bg-primary text-primary-content'
							: index < at
								? 'bg-primary/15 text-primary'
								: 'border border-base-300 bg-base-200'
					]}
				>
					{#if index < at}<Check class="h-4 w-4" />{:else}{index + 1}{/if}
				</span>
				<!-- Four names do not fit on a phone: only where you are is spelled out. -->
				<span class={['whitespace-nowrap', steps.length > 3 && index !== at && 'max-sm:sr-only']}
					>{step.label}</span
				>
			</button>
		</li>
	{/each}
</ol>
