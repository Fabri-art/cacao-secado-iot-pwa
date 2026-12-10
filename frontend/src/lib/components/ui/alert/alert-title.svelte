<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLHeadingElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<h5
	data-slot="alert-title"
	class={cn('font-semibold leading-snug tracking-tight', className)}
	{...restProps}
>
	{@render children?.()}
</h5>
