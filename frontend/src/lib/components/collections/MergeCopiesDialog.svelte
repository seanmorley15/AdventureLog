<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		mergeDuplicates,
		skipReasonKey,
		type MergeResult,
		type MyDuplicate
	} from '#lib/collections/merge-copies.js';

	/**
	 * Your copies of this trip's locations, from when you left it: what merging each back would do
	 * (a dry run), then the merge. A copy that cannot merge says why and cannot be ticked.
	 */
	interface Props {
		collectionId: string;
		copies: MyDuplicate[];
		/** The copies that merged. */
		onmerged: (copyIds: string[]) => void;
		onclose: () => void;
	}

	let { collectionId, copies, onmerged, onclose }: Props = $props();

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `merge-copies-${uid}`;
	const target = untrack(() => ({ collectionId, copies }));
	const mergeable = target.copies.filter(
		(copy) => copy.unmatched_visits === 0 && copy.hidden_visits === 0
	);
	let selected = $state<string[]>(mergeable.map((copy) => copy.copy_id));
	let phase = $state<'checking' | 'ready' | 'error'>('checking');
	let preview = $state<MergeResult | null>(null);
	let checkError = $state('');
	let busy = $state(false);

	const joined = $derived(
		new Map((preview?.merged ?? []).map((entry) => [entry.copy_id, entry.visits_joined]))
	);
	const skipped = $derived(
		new Map((preview?.skipped ?? []).map((entry) => [entry.copy_id, entry.reason]))
	);
	/** Why a copy cannot merge: the dry run's reason, or its unmatched visits. */
	function blocked(copy: MyDuplicate): string | null {
		const reason = skipped.get(copy.copy_id);
		if (reason) return $t(skipReasonKey(reason));
		if (copy.unmatched_visits > 0) {
			return $t('merge_copies.unmatched', { values: { count: copy.unmatched_visits } });
		}
		if (copy.hidden_visits > 0) return $t(skipReasonKey('hidden_visits'));
		return null;
	}
	const chosen = $derived(
		selected.filter((id) => !skipped.has(id) && mergeable.some((copy) => copy.copy_id === id))
	);

	async function check() {
		phase = 'checking';
		if (!mergeable.length) {
			preview = { merged: [], skipped: [] };
			phase = 'ready';
			return;
		}
		const answer = await mergeDuplicates(
			target.collectionId,
			mergeable.map((copy) => copy.copy_id),
			true
		);
		if (answer.ok) {
			preview = answer.result;
			phase = 'ready';
		} else {
			checkError = apiErrorMessage(answer.error, $t('merge_copies.failed'));
			phase = 'error';
		}
	}

	onMount(() => {
		dialog.showModal();
		void check();
	});

	function toggle(id: string, checked: boolean) {
		selected = checked ? [...selected, id] : selected.filter((entry) => entry !== id);
	}

	async function merge() {
		if (busy || !chosen.length || phase !== 'ready') return;
		busy = true;
		try {
			const answer = await mergeDuplicates(target.collectionId, chosen, false);
			if (!answer.ok) {
				addToast('error', apiErrorMessage(answer.error, $t('merge_copies.failed')));
				return;
			}
			const { merged, skipped: left } = answer.result;
			const parts = [
				merged.length ? $t('merge_copies.done', { values: { count: merged.length } }) : '',
				...left.map((entry) => {
					const name = target.copies.find((copy) => copy.copy_id === entry.copy_id)?.name ?? '';
					return $t('merge_copies.skipped_named', {
						values: { name, reason: $t(skipReasonKey(entry.reason)) }
					});
				})
			].filter(Boolean);
			addToast(merged.length ? 'success' : 'warning', parts.join(' '), merged.length ? 5000 : 8000);
			onmerged(merged.map((entry) => entry.copy_id));
			dialog?.close();
		} finally {
			busy = false;
		}
	}
</script>

<dialog bind:this={dialog} class="modal" aria-labelledby={titleId} {onclose}>
	<div class="modal-box max-w-lg">
		<h3 id={titleId} class="text-xl font-bold">{$t('merge_copies.title')}</h3>
		<p class="py-3 text-sm text-base-content/70">{$t('merge_copies.intro')}</p>

		{#if phase === 'checking'}
			<p class="flex items-center gap-2 py-2 text-sm text-base-content/70">
				<span class="loading loading-spinner loading-sm"></span>
				{$t('merge_copies.checking')}
			</p>
		{:else if phase === 'error'}
			<div role="alert" class="alert alert-error alert-soft text-sm">
				<span>{checkError}</span>
				<button class="btn btn-sm" onclick={check}>{$t('adventures.leave_retry')}</button>
			</div>
		{/if}

		<ul class="max-h-80 space-y-1 overflow-y-auto">
			{#each target.copies as copy (copy.copy_id)}
				{@const why = blocked(copy)}
				<li>
					<label
						class="flex items-start gap-2 rounded-lg px-2 py-1.5 {why
							? 'cursor-default opacity-70'
							: 'cursor-pointer hover:bg-base-200'}"
					>
						<input
							type="checkbox"
							class="checkbox checkbox-primary checkbox-sm mt-0.5"
							checked={!why && selected.includes(copy.copy_id)}
							disabled={Boolean(why) || phase !== 'ready'}
							onchange={(event) => toggle(copy.copy_id, event.currentTarget.checked)}
						/>
						<span class="min-w-0 flex-1">
							<span class="block text-sm font-medium">{copy.name}</span>
							<span class="block text-xs text-base-content/60">
								{$t('merge_copies.visits', {
									values: { mine: copy.my_visits, matching: copy.original_visits_matching }
								})}
							</span>
							{#if why}
								<span class="block text-xs text-warning">{why}</span>
							{:else if phase === 'ready' && joined.has(copy.copy_id)}
								<span class="block text-xs text-success">
									{$t('merge_copies.will_join', {
										values: { count: joined.get(copy.copy_id) ?? 0 }
									})}
								</span>
							{/if}
						</span>
					</label>
				</li>
			{/each}
		</ul>

		<div class="modal-action">
			<form method="dialog">
				<button class="btn btn-ghost" disabled={busy}>{$t('adventures.cancel')}</button>
			</form>
			<button
				class="btn btn-primary"
				disabled={busy || phase !== 'ready' || chosen.length === 0}
				onclick={merge}
			>
				{#if busy}
					<span class="loading loading-spinner loading-xs"></span>
				{/if}
				{$t('merge_copies.confirm', { values: { count: chosen.length } })}
			</button>
		</div>
	</div>
	<form method="dialog" class="modal-backdrop"><button>close</button></form>
</dialog>
