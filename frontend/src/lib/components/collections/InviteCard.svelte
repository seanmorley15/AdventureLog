<!-- An invitation to a collection, with its answer. Accepting opens the collection. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { goto } from '$app/navigation';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { formatLocalDate, type DateFormatPreference } from '#lib/dateFormat.js';
	import { addToast } from '#lib/toasts.js';
	import type { CollectionInvite } from '#lib/types.js';
	import Check from '~icons/mdi/check';
	import EmailOpen from '~icons/mdi/email-open-outline';

	interface Props {
		invite: CollectionInvite;
		dateFormat?: DateFormatPreference;
		onDeclined: () => void;
	}

	let { invite, dateFormat, onDeclined }: Props = $props();

	let busy = $state(false);
	const inviter = $derived(
		[invite.collection_user_first_name, invite.collection_user_last_name]
			.filter(Boolean)
			.join(' ') || invite.collection_owner_username
	);

	async function answer(accept: boolean) {
		busy = true;
		const failed = $t(accept ? 'invites.accept_failed' : 'invites.decline_failed');
		try {
			const res = await fetch(
				`/api/collections/${invite.collection}/invitation/${accept ? 'accept' : 'decline'}/`,
				{ method: 'POST', headers: { 'Content-Type': 'application/json' } }
			);
			if (!res.ok) {
				addToast('error', apiErrorMessage(await res.json().catch(() => null), failed));
				return;
			}
		} catch {
			addToast('error', failed);
			return;
		} finally {
			busy = false;
		}
		// Outside the try: a failed navigation is not a failed answer.
		if (accept) {
			addToast('success', $t('invites.joined', { values: { name: invite.name } }));
			await goto(`/collections/${invite.collection}`, { refreshAll: true });
		} else {
			addToast('success', $t('invites.declined_name', { values: { name: invite.name } }));
			onDeclined();
		}
	}
</script>

<div
	class="flex flex-col gap-4 rounded-box border border-base-300 bg-gradient-to-r rtl:bg-gradient-to-l from-primary/15 to-base-100 to-60% p-4 shadow-sm sm:flex-row sm:items-center sm:p-5"
>
	<div class="flex min-w-0 flex-1 items-start gap-3">
		<div class="shrink-0 rounded-xl bg-primary/10 p-2 text-primary">
			<EmailOpen class="h-6 w-6" />
		</div>
		<div class="min-w-0">
			<p class="text-lg leading-snug font-semibold wrap-anywhere">
				{$t('invites.invited_you', { values: { name: inviter, collection: invite.name } })}
			</p>
			<p class="mt-1 text-sm text-base-content/70">
				{$t(`share.role_chip_${invite.role ?? 'editor'}`)} · {formatLocalDate(
					invite.created_at,
					dateFormat
				)}
			</p>
		</div>
	</div>
	<div class="flex shrink-0 gap-2 max-sm:*:flex-1">
		<button type="button" class="btn btn-outline" disabled={busy} onclick={() => answer(false)}>
			{$t('invites.decline')}
		</button>
		<button type="button" class="btn btn-primary" disabled={busy} onclick={() => answer(true)}>
			<Check class="h-5 w-5" />
			{$t('invites.accept')}
		</button>
	</div>
</div>
