<script lang="ts">
	import { onMount, tick, untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import { intlLocale } from '#lib/i18n-locales.js';
	import type { CommentInboxItem, NotificationItem } from '#lib/types.js';
	import type { Schemas } from '#lib/api/index.js';
	import NotificationRow from './NotificationRow.svelte';
	import BellOutline from '~icons/mdi/bell-outline';
	import PersonAvatar from './collections/discussion/PersonAvatar.svelte';
	import CheckAll from '~icons/mdi/check-all';

	interface Props {
		/** Unread counts from the session lookup, so the badge needs no request of its own. */
		initialCommentUnread?: number;
		initialNotificationUnread?: number;
	}

	let { initialCommentUnread = 0, initialNotificationUnread = 0 }: Props = $props();

	// Window focus refreshes the badge, at most once a minute.
	const FOCUS_REFRESH_MS = 60_000;
	let lastLoad = Date.now();

	let open = $state(false);
	// The badge counts comments and notifications together. Each count is the last one the server
	// gave for its own list, so a request that fails leaves only its own count as it was.
	let commentUnread = $state(untrack(() => initialCommentUnread));
	let notificationUnread = $state(untrack(() => initialNotificationUnread));
	const unread = $derived(commentUnread + notificationUnread);
	// null until each list first loads; the two render on their own.
	let items = $state<CommentInboxItem[] | null>(null);
	let notifications = $state<NotificationItem[] | null>(null);
	let loading = $state(false);
	let commentsFailed = $state(false);
	// "Load more" asks for a longer list: 20, then 50, then 100 (the most the server gives).
	const LIMITS = [20, 50, 100];
	let limitIndex = $state(0);
	const canLoadMore = $derived(
		limitIndex < LIMITS.length - 1 && (items?.length ?? 0) >= LIMITS[limitIndex]
	);
	const shownNotifications = $derived(notifications ?? []);
	const shownComments = $derived(items ?? []);
	// Notifications the server already counts as read (marked on open), though they still show as
	// new until the next load: removing one must not lower the badge again.
	const counted = new Set<string>();
	let root: HTMLDivElement | undefined = $state();
	let trigger: HTMLButtonElement | undefined = $state();
	let panel: HTMLDivElement | undefined = $state();
	const uid = $props.id();
	const panelId = `inbox-${uid}`;

	/** True when the notifications loaded, so the ones now shown may be marked read. */
	async function load(): Promise<boolean> {
		lastLoad = Date.now();
		loading = true;
		// Each request stands alone: one failing (or the network) leaves the other's result in place.
		const [commentsRes, notificationsRes] = await Promise.all([
			fetch(`/api/comments/inbox/?limit=${LIMITS[limitIndex]}`).catch(() => null),
			fetch('/api/notifications/?page_size=20').catch(() => null)
		]);
		let notificationsOk = false;
		try {
			if (notificationsRes?.ok) {
				const data = (await notificationsRes.json()) as Schemas['PaginatedNotificationList'];
				notifications = data.results ?? [];
				notificationUnread = data.unread_count ?? 0;
				notificationsOk = true;
			}
		} catch {
			// A body that would not parse counts as a failed request.
		}
		try {
			if (commentsRes?.ok) {
				const data = await commentsRes.json();
				commentUnread = data.unread_count ?? 0;
				items = data.comments ?? [];
				commentsFailed = false;
			} else {
				commentsFailed = true;
			}
		} catch {
			commentsFailed = true;
		}
		loading = false;
		return notificationsOk;
	}

	async function loadMore() {
		limitIndex += 1;
		await load();
	}

	/**
	 * Opening the inbox is seeing the notifications it shows: those are marked read by id, so one
	 * that arrives meanwhile, or sits beyond the first page, stays unread. They stay marked in the
	 * list until the next open.
	 */
	async function markNotificationsRead() {
		const ids = (notifications ?? [])
			.filter((item) => !item.read && !counted.has(item.id))
			.map((item) => item.id);
		if (!ids.length) return;
		try {
			const res = await fetch('/api/notifications/mark-read/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ ids } satisfies Schemas['MarkNotificationsReadRequest'])
			});
			if (res.ok) {
				const data = (await res.json()) as Schemas['UnreadCount'];
				notificationUnread = data.unread_count;
				for (const id of ids) counted.add(id);
			}
		} catch {
			// Still unread; the next open tries again.
		}
	}

	/** The person left the visit, so its notification is gone: drop the row and its share of the badge. */
	function dropNotification(item: NotificationItem) {
		notifications = (notifications ?? []).filter((n) => n.id !== item.id);
		// Only a row still counted unread lowers the badge; opening the inbox may already have cleared it.
		if (!item.read && !counted.has(item.id) && notificationUnread > 0) {
			notificationUnread -= 1;
			counted.add(item.id);
		}
	}

	/** "Mark all read": every comment and every notification, also those beyond the first page. */
	async function markRead() {
		// Each request stands alone: one failing (or the network) leaves the other's result in place.
		const [comments, notes] = await Promise.all([
			fetch('/api/comments/inbox/mark-seen/', { method: 'POST' }).catch(() => null),
			// Leaving `ids` out marks all of them: what this button promises.
			fetch('/api/notifications/mark-read/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({} satisfies Schemas['MarkNotificationsReadRequest'])
			}).catch(() => null)
		]);
		if (comments?.ok) {
			commentUnread = 0;
			items = (items ?? []).map((item) => ({ ...item, unread: false }));
		}
		if (notes?.ok) {
			notificationUnread = 0;
			notifications = (notifications ?? []).map((item) => ({ ...item, read: true }));
		}
	}

	/** Close the panel; from inside it (Escape), focus goes back to the inbox button. */
	function close(returnFocus = false) {
		open = false;
		if (returnFocus) trigger?.focus();
	}

	function onPanelKeydown(event: KeyboardEvent) {
		if (event.key !== 'Escape') return;
		event.stopPropagation();
		close(true);
	}

	async function toggle() {
		open = !open;
		if (!open) return;
		// A dialog: focus moves into it, so a keyboard or screen reader user is in the panel.
		void tick().then(() => panel?.focus());
		const loaded = await load();
		// Only notifications that loaded and are on screen count as seen.
		if (loaded && open) void markNotificationsRead();
	}

	function href(item: CommentInboxItem) {
		const view = item.thread === 'story' ? 'story' : 'discussion';
		return `/collections/${item.collection.id}?view=${view}#comment-${item.id}`;
	}

	function when(value: string) {
		// The app's language, not the browser's.
		// A malformed tag would make Intl throw: then the runtime's default.
		return new Date(value).toLocaleString(intlLocale($locale), {
			month: 'short',
			day: 'numeric',
			hour: 'numeric',
			minute: '2-digit'
		});
	}

	onMount(() => {
		const onFocus = () => {
			if (Date.now() - lastLoad >= FOCUS_REFRESH_MS) void load();
		};
		const onClick = (event: MouseEvent) => {
			// The path as dispatched: a click that removed its own row (Remove me) is still inside.
			if (open && root && !event.composedPath().includes(root)) open = false;
		};
		window.addEventListener('focus', onFocus);
		document.addEventListener('click', onClick);
		return () => {
			window.removeEventListener('focus', onFocus);
			document.removeEventListener('click', onClick);
		};
	});
</script>

<div bind:this={root} class="dropdown dropdown-end" class:dropdown-open={open}>
	<button
		type="button"
		class="btn btn-ghost btn-square relative"
		aria-label={unread > 0
			? $t('comments.inbox_unread', { values: { count: unread } })
			: $t('comments.inbox_title')}
		title={$t('comments.inbox_title')}
		aria-haspopup="dialog"
		aria-expanded={open}
		aria-controls={open ? panelId : undefined}
		bind:this={trigger}
		onclick={toggle}
	>
		{#if unread > 0}
			<span class="absolute -top-1 -right-1 badge badge-primary badge-xs" aria-hidden="true"
				>{unread > 99 ? '99+' : unread}</span
			>
		{/if}
		<BellOutline class="h-5 w-5" />
	</button>
	{#if open}
		<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
		<div
			id={panelId}
			bind:this={panel}
			class="dropdown-content mt-2 w-80 max-sm:fixed max-sm:inset-x-3 max-sm:top-16 max-sm:mt-0 max-sm:w-auto rounded-box border border-base-300 bg-base-100 p-3 shadow-lg focus:outline-none"
			role="dialog"
			aria-labelledby="{panelId}-title"
			tabindex="-1"
			onkeydown={onPanelKeydown}
		>
			<div class="mb-2 flex items-center justify-between gap-2 px-1">
				<h2 id="{panelId}-title" class="font-semibold">{$t('comments.inbox_title')}</h2>
				{#if unread > 0}
					<button
						type="button"
						class="btn btn-ghost btn-xs gap-1 text-sm font-normal"
						onclick={markRead}
					>
						<CheckAll class="h-4 w-4" />
						{$t('comments.mark_read')}
					</button>
				{/if}
			</div>
			{#if loading && items === null && notifications === null}
				<div class="flex justify-center py-6">
					<span class="loading loading-spinner loading-sm"></span>
				</div>
			{:else if shownComments.length === 0 && shownNotifications.length === 0 && !commentsFailed}
				<p class="px-1 py-6 text-center text-sm text-base-content/70">
					{$t('comments.inbox_empty')}
				</p>
			{:else}
				<div class="max-h-[60vh] overflow-y-auto mask-b-from-[calc(100%-1.5rem)] pb-5">
					{#if shownNotifications.length > 0}
						<h3 class="px-1 pt-1 text-xs font-semibold uppercase text-base-content/70">
							{$t('notifications.section_title')}
						</h3>
						<ul class="flex flex-col">
							{#each shownNotifications as item (item.id)}
								<li>
									<NotificationRow
										{item}
										onnavigate={() => (open = false)}
										onremoved={dropNotification}
									/>
								</li>
							{/each}
						</ul>
					{/if}
					{#if shownComments.length > 0}
						{#if shownNotifications.length > 0}
							<h3 class="px-1 pt-2 text-xs font-semibold uppercase text-base-content/70">
								{$t('notifications.comments_title')}
							</h3>
						{/if}
						<ul class="menu w-full flex-nowrap p-0">
							{#each shownComments as item (item.id)}
								<li>
									<a
										href={href(item)}
										class="flex flex-col items-start gap-0.5"
										onclick={() => (open = false)}
									>
										<span class="flex w-full items-center gap-2">
											{#if item.unread}
												<span class="h-2 w-2 shrink-0 rounded-full bg-primary" aria-hidden="true"
												></span>
												<span class="sr-only">{$t('comments.unread')}</span>
											{/if}
											{#if item.author?.username}
												<!-- The whole entry is a link, so the avatar is not one. -->
												<PersonAvatar person={item.author} size="xs" linked={false} />
											{/if}
											<span class="truncate text-sm font-semibold">{item.author_name}</span>
											{#if item.mentions_me}
												<span class="badge badge-primary badge-xs">@</span>
											{/if}
											<span class="ml-auto shrink-0 text-xs text-base-content/70"
												>{when(item.created_at)}</span
											>
										</span>
										<span class="line-clamp-2 text-xs text-base-content/70">{item.excerpt}</span>
										<span class="text-xs text-base-content/70">
											{item.collection.name} ·
											{item.thread === 'story' ? $t('comments.on_story') : $t('comments.on_plan')}
											{#if item.day_index}
												· {$t('story.day_n', { values: { n: item.day_index } })}
											{/if}
										</span>
									</a>
								</li>
							{/each}
						</ul>
						{#if canLoadMore}
							<button
								type="button"
								class="btn btn-ghost btn-sm mt-1 w-full"
								disabled={loading}
								onclick={loadMore}
							>
								{$t('comments.load_more')}
							</button>
						{/if}
					{:else if commentsFailed}
						<p class="px-1 py-3 text-center text-xs text-base-content/70">
							{loading ? '' : $t('comments.inbox_load_failed')}
						</p>
					{/if}
				</div>
			{/if}
		</div>
	{/if}
</div>
