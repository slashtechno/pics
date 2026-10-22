<script lang="ts">
	import Panzoom, { type PanzoomObject } from '@panzoom/panzoom';
	import { untrack } from 'svelte';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { fullScale, wheelIntent, ZOOM_EPSILON } from './zoom';

	/**
	 * One photo fitted to its box, which you can zoom into and pan around: drag, scroll or trackpad to pan,
	 * pinch / Ctrl + scroll / double-click to zoom. `src` is the preview; once zoomed in, `full` (the original)
	 * fades in over it in the same box, so the framing does not move when the sharp one arrives. The photo
	 * keeps its zoom and pan when `src` changes; a new `resetKey` fits it again. `zoomed` is two-way: the
	 * parent can ask for 100% (true) or fit (false), and a gesture reports back.
	 */
	let {
		src,
		full,
		alt,
		zoomed = $bindable(false),
		resetKey,
		onfullerror
	}: { src: string; full: string | null; alt: string; zoomed: boolean; resetKey: unknown; onfullerror?: () => void } = $props();

	let box = $state<HTMLElement>();
	let layer = $state<HTMLElement>();
	let pz = $state.raw<PanzoomObject>();
	let natural = $state<{ w: number; h: number }>();
	let fullImg = $state<HTMLImageElement>();
	let fullLoaded = $state(false);

	$effect(() => {
		void full;
		natural = undefined;
		fullLoaded = false;
	});

	$effect(() => {
		if (!box || !layer) return;
		const el = layer;
		const target = box;
		const z = Panzoom(el, {
			minScale: 1,
			maxScale: 8,
			contain: 'outside',
			panOnlyWhenZoomed: true,
			cursor: 'inherit',
			animate: false,
			// Panzoom would also stop the event, and the loupe's swipe listens on an ancestor.
			handleStartEvent: (e) => e.preventDefault()
		});
		const report = () => (zoomed = z.getScale() > 1 + ZOOM_EPSILON);
		el.addEventListener('panzoomchange', report);

		// Trackpad pinch and scroll both arrive as wheel events (wheelIntent tells them apart). Not passive: the browser must not scroll or zoom the page.
		const onWheel = (e: WheelEvent) => {
			e.preventDefault();
			const intent = wheelIntent(e, z.getScale());
			if ('zoomTo' in intent) z.zoomToPoint(intent.zoomTo, e);
			else z.pan(intent.panBy.x, intent.panBy.y, { relative: true });
		};
		// Safari reports a pinch as gesture events, not as ctrl + wheel.
		let gestureStart = 1;
		const onGestureStart = (e: Event) => (e.preventDefault(), (gestureStart = z.getScale()));
		const onGestureChange = (e: Event) => {
			e.preventDefault();
			const g = e as Event & { scale: number; clientX: number; clientY: number };
			z.zoomToPoint(gestureStart * g.scale, g);
		};
		const onDouble = (e: MouseEvent) => {
			if (z.getScale() > 1 + ZOOM_EPSILON) return z.reset();
			const to = natural ? fullScale(natural, { w: target.clientWidth, h: target.clientHeight }) : 0;
			if (to > 1) z.zoomToPoint(to, e);
			else zoomed = true; // the original is still loading: the effect below zooms once it has
		};
		target.addEventListener('wheel', onWheel, { passive: false });
		target.addEventListener('gesturestart', onGestureStart);
		target.addEventListener('gesturechange', onGestureChange);
		target.addEventListener('dblclick', onDouble);
		pz = z;
		return () => {
			target.removeEventListener('wheel', onWheel);
			target.removeEventListener('gesturestart', onGestureStart);
			target.removeEventListener('gesturechange', onGestureChange);
			target.removeEventListener('dblclick', onDouble);
			el.removeEventListener('panzoomchange', report);
			z.destroy();
			pz = undefined;
		};
	});

	// The parent's side of `zoomed`: fit, or 100% once the original's size is known.
	$effect(() => {
		if (!pz || !box) return;
		const at = pz.getScale();
		if (!zoomed && at > 1 + ZOOM_EPSILON) pz.reset();
		else if (zoomed && at <= 1 + ZOOM_EPSILON && natural) {
			pz.zoom(fullScale(natural, { w: box.clientWidth, h: box.clientHeight }));
		}
	});

	// Pinch and double-click can go to 200% of the original, however small the screen made the fit.
	$effect(() => {
		if (pz && box && natural) pz.setOptions({ maxScale: Math.max(8, fullScale(natural, { w: box.clientWidth, h: box.clientHeight }) * 2) });
	});

	// Only a change of key refits; the first run must not undo a zoom the parent mounted us with.
	let lastKey = untrack(() => resetKey);
	$effect(() => {
		if (resetKey === lastKey) return;
		lastKey = resetKey;
		pz?.reset();
	});
</script>

<div bind:this={box} class="size-full overflow-hidden {zoomed ? 'cursor-grab active:cursor-grabbing' : ''}">
	<div bind:this={layer} class="relative size-full">
		<PhotoImage {src} {alt} fit="contain" lazy={false} />
		{#if full}
			{#key full}
				<img
					bind:this={fullImg}
					src={full}
					{alt}
					draggable="false"
					class="absolute inset-0 size-full object-contain transition-opacity duration-150 {fullLoaded ? 'opacity-100' : 'opacity-0'}"
					onload={() => {
						natural = { w: fullImg!.naturalWidth, h: fullImg!.naturalHeight };
						fullLoaded = true;
					}}
					onerror={() => onfullerror?.()}
				/>
			{/key}
		{/if}
	</div>
</div>
