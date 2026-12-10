<script lang="ts" module>
	import { tv, type VariantProps } from 'tailwind-variants';

	export const badgeVariants = tv({
		base: 'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors whitespace-nowrap',
		variants: {
			variant: {
				default: 'border-transparent bg-slate-900 text-white',
				secondary: 'border-slate-200 bg-slate-100 text-slate-800',
				outline: 'border-slate-300 bg-transparent text-slate-800',
				success: 'border-emerald-200 bg-emerald-50 text-emerald-800',
				warning: 'border-amber-300 bg-amber-50 text-amber-900',
				destructive: 'border-red-300 bg-red-50 text-red-800',
				info: 'border-sky-200 bg-sky-50 text-sky-900'
			}
		},
		defaultVariants: {
			variant: 'default'
		}
	});

	export type BadgeVariant = VariantProps<typeof badgeVariants>['variant'];
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { cn } from '$lib/utils';

	interface Props extends HTMLAttributes<HTMLSpanElement> {
		variant?: BadgeVariant;
		children?: Snippet;
	}

	let { class: className, variant = 'default', children, ...restProps }: Props = $props();
</script>

<span data-slot="badge" class={cn(badgeVariants({ variant }), className)} {...restProps}>
	{@render children?.()}
</span>
