<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLTdAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLTdAttributes {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<td
	data-slot="table-cell"
	class={cn('px-3 py-2.5 align-middle text-sm text-zinc-900 whitespace-nowrap', className)}
	{...restProps}
>
	{@render children?.()}
</td>
