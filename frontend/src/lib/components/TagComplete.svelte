<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import CloseIcon from '~icons/mdi/close';

	interface Props {
		tags: string[] | undefined | null;
	}

	let { tags = $bindable() }: Props = $props();

	let allTags: string[] = $state([]);
	let inputVal: string = $state('');

	if (tags == null || tags == undefined) {
		tags = [];
	}

	onMount(async () => {
		let res = await fetch('/activities', {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			}
		});
		let data = await res.json();
		if (data && data.activities) {
			allTags = data.activities;
		}
	});

	function addActivity() {
		if (inputVal && tags) {
			const trimmedInput = inputVal.trim().toLocaleLowerCase();
			if (trimmedInput && !tags.includes(trimmedInput)) {
				tags = [...tags, trimmedInput];
				inputVal = '';
			}
		}
	}

	function removeActivity(item: string) {
		if (tags) {
			tags = tags.filter((activity) => activity !== item);
		}
	}

	let filteredItems = $derived(
		allTags.filter(function (activity) {
			return (
				activity.toLowerCase().includes(inputVal.toLowerCase()) &&
				(!tags || !tags.includes(activity))
			);
		})
	);
</script>

<div class="relative">
	<div class="join w-full">
		<input
			type="text"
			class="input join-item min-w-0 flex-1"
			placeholder={$t('adventures.add_a_tag')}
			aria-label={$t('adventures.add_a_tag')}
			bind:value={inputVal}
			onkeydown={(e) => {
				if (e.key === 'Enter') {
					e.preventDefault();
					addActivity();
				}
			}}
		/>
		<button type="button" class="btn btn-outline join-item h-auto" onclick={addActivity}>
			{$t('adventures.add')}
		</button>
	</div>
	{#if inputVal && filteredItems.length > 0}
		<ul
			class="absolute z-10 mt-1 max-h-60 w-full overflow-auto rounded-box border border-base-300 bg-base-100 p-1 shadow-lg"
		>
			{#each filteredItems as item (item)}
				<li>
					<button
						type="button"
						class="w-full cursor-pointer rounded-field px-3 py-2 text-start hover:bg-base-200"
						onclick={() => {
							inputVal = item;
							addActivity();
						}}
					>
						{item}
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</div>

{#if tags?.length}
	<ul class="mt-2 flex flex-wrap gap-2">
		{#each tags as tag (tag)}
			<li
				class="flex max-w-full items-center gap-1 rounded-field border border-base-300 bg-base-200 ps-3 text-sm"
			>
				<span class="truncate">{tag}</span>
				<button
					type="button"
					class="btn btn-square btn-ghost btn-sm"
					aria-label="{$t('adventures.remove')}: {tag}"
					onclick={() => removeActivity(tag)}
				>
					<CloseIcon class="h-4 w-4" />
				</button>
			</li>
		{/each}
	</ul>
{/if}
