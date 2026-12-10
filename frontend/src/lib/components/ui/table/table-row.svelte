<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLTableRowElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<tr
	data-slot="table-row"
	class={cn('border-b border-zinc-100 transition-colors hover:bg-zinc-50/80', className)}
	{...restProps}
>
	{@render children?.()}
</tr>
