<script lang="ts">
	import {
		getAvatarGradient,
		getAvatarSeed,
		getUserInitials,
		type AvatarUser
	} from '#lib/avatar.js';

	interface Props {
		user?: AvatarUser & { profile_pic?: string | null };
		profilePic?: string | null | undefined;
		alt?: string;
		/** Its size and shape, for the photo and the initials alike. */
		className?: string;
		textClass?: string;
	}

	let {
		user = {},
		profilePic = undefined,
		alt = '',
		className = 'w-10 h-10 rounded-full',
		textClass = 'text-sm'
	}: Props = $props();

	let pic = $derived(profilePic ?? user.profile_pic ?? null);
	let initials = $derived(getUserInitials(user));
	let gradient = $derived(getAvatarGradient(getAvatarSeed(user)));
</script>

{#if pic}
	<img src={pic} {alt} class="object-cover {className}" />
{:else}
	<div
		class="flex items-center justify-center font-semibold select-none leading-none aspect-square {textClass} {className}"
		style="background: {gradient}; color: #fff;"
		role={alt ? 'img' : undefined}
		aria-label={alt || undefined}
		aria-hidden={!alt}
	>
		{initials}
	</div>
{/if}
