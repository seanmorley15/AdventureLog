<script lang="ts">
	import { t } from 'svelte-i18n';
	import PersonAvatar from '#lib/components/collections/discussion/PersonAvatar.svelte';
	import { travelerName, travelerPerson } from '#lib/travelers.js';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import type { Visit } from '#lib/types.js';
	import { answerVisitConfirm } from '#lib/visit-confirm.js';
	import LastTravelerConfirm from './LastTravelerConfirm.svelte';

	interface Props {
		visit: Visit;
		/** The signed-in user; without one there are no join or leave buttons. */
		currentUserUuid?: string | null;
		/** Called with the visit as it is now, or null when leaving deleted it. */
		onchange?: (visit: Visit | null) => void;
	}

	let { visit, currentUserUuid = null, onchange }: Props = $props();

	let busy = $state(false);
	let isTraveler = $derived(
		Boolean(currentUserUuid && visit.travelers?.some((person) => person.uuid === currentUserUuid))
	);

	// Leaving a visit you are alone on would only delete it, which the delete button is for.
	let hasOthers = $derived(
		Boolean(visit.travelers?.some((person) => person.uuid !== currentUserUuid))
	);
	// Put on it by someone else before it started: you say whether you went instead.
	let pending = $derived(Boolean(currentUserUuid && visit.needs_confirmation));
	let canAct = $derived(Boolean(currentUserUuid) && !pending && (!isTraveler || hasOthers));
	let confirmingNo = $state(false);

	/** "Yes, I went" / "No". No on a visit nobody else is on deletes it, so that is asked first. */
	function answer(went: boolean) {
		if (busy) return;
		if (!went && !hasOthers) confirmingNo = true;
		else void sendAnswer(went);
	}

	async function sendAnswer(went: boolean) {
		busy = true;
		try {
			const result = await answerVisitConfirm(visit.id, went);
			if (result.ok) {
				onchange?.(result.visit);
				addToast(
					'success',
					went ? $t('notifications.confirmed_went') : $t('notifications.removed')
				);
			} else {
				addToast('error', apiErrorMessage(result.error, $t('notifications.answer_failed')));
			}
		} finally {
			busy = false;
		}
	}

	async function send(action: 'join' | 'leave') {
		busy = true;
		try {
			const response = await fetch(`/api/visits/${visit.id}/${action}/`, { method: 'POST' });
			if (response.status === 204) {
				onchange?.(null);
			} else if (response.ok) {
				onchange?.((await response.json()) as Visit);
			} else {
				const data = await response.json().catch(() => null);
				addToast(
					'error',
					apiErrorMessage(
						data,
						$t(action === 'join' ? 'visits.join_failed' : 'visits.leave_failed')
					)
				);
			}
		} catch {
			addToast('error', $t(action === 'join' ? 'visits.join_failed' : 'visits.leave_failed'));
		} finally {
			busy = false;
		}
	}
</script>

<!-- Travelers are left out of the visit when the viewer may not see them. -->
{#if visit.travelers}
	<div class="mt-3 flex flex-wrap items-center gap-2">
		<!-- The names follow as text, so the avatars are only decoration. -->
		<div class="flex -space-x-1" aria-hidden="true">
			{#each visit.travelers as person (person.uuid)}
				<PersonAvatar person={travelerPerson(person)} size="sm" linked={false} />
			{/each}
		</div>
		<span class="sr-only">{$t('visits.who_was_there')}:</span>
		<span class="text-xs text-base-content/70">
			{visit.travelers
				.map((person) => {
					const label = person.uuid === currentUserUuid ? $t('visits.you') : travelerName(person);
					return person.pending ? `${label} (${$t('visits.not_confirmed')})` : label;
				})
				.join(', ')}
		</span>
		{#if canAct}
			<button
				type="button"
				class="btn btn-ghost btn-xs"
				disabled={busy}
				onclick={() => send(isTraveler ? 'leave' : 'join')}
			>
				{isTraveler ? $t('visits.i_wasnt_there') : $t('visits.i_was_there_too')}
			</button>
		{/if}
	</div>
{/if}

{#if pending}
	<div
		class="mt-2 flex flex-wrap items-center gap-2 rounded-lg border border-info/30 bg-info/10 px-2 py-1.5"
		role="group"
		aria-label={$t('notifications.did_you_go')}
	>
		<span class="flex-1 text-xs">{$t('visits.did_you_go')}</span>
		<button
			type="button"
			class="btn btn-ghost btn-xs"
			disabled={busy}
			onclick={() => answer(false)}
		>
			{$t('notifications.answer_no')}
		</button>
		<button
			type="button"
			class="btn btn-primary btn-xs"
			disabled={busy}
			onclick={() => answer(true)}
		>
			{$t('notifications.yes_i_went')}
		</button>
	</div>
{/if}

{#if confirmingNo}
	<LastTravelerConfirm
		onconfirm={() => {
			confirmingNo = false;
			void sendAnswer(false);
		}}
		onclose={() => (confirmingNo = false)}
	/>
{/if}
