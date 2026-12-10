<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLHeadingElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<h3
	data-slot="card-title"
	class={cn('text-base font-semibold leading-none tracking-tight', className)}
	{...restProps}
>
	{@render children?.()}
</h3>
