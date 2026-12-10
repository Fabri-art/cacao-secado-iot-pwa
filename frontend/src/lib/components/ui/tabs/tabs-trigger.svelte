<script lang="ts">
	import { getContext, type Snippet } from 'svelte';
	import type { HTMLButtonAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';
	import { TABS_CONTEXT_KEY, type TabsContext } from './tabs.svelte';

	interface Props extends HTMLButtonAttributes {
		value: string;
		children?: Snippet;
	}

	let { value, class: className, children, ...restProps }: Props = $props();

	const ctx = getContext<TabsContext>(TABS_CONTEXT_KEY);
	let isActive = $derived(ctx.getValue() === value);
</script>

<button
	data-slot="tabs-trigger"
	type="button"
	role="tab"
	aria-selected={isActive}
	data-state={isActive ? 'active' : 'inactive'}
	onclick={() => ctx.setValue(value)}
	class={cn(
		'inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs sm:text-sm font-semibold transition-all cursor-pointer whitespace-nowrap',
		isActive
			? 'bg-white text-slate-950 shadow-xs ring-1 ring-slate-200'
			: 'text-slate-600 hover:text-slate-950',
		className
	)}
	{...restProps}
>
	{@render children?.()}
</button>
