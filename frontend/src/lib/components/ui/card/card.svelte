<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLDivElement> {
		children?: Snippet;
	}

	let { class: className, children, ...restProps }: Props = $props();
</script>

<div
	data-slot="card"
	class={cn('rounded-xl border border-slate-200 bg-white text-slate-950 shadow-xs', className)}
	{...restProps}
>
	{@render children?.()}
</div>
