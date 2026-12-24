# Web UI

A static SvelteKit app in `web/`, served by the hub and the importer, which build it when it is missing or out of date.

| Piece | What it does |
|---|---|
| Tailwind CSS v4 | Utility classes; no hand-written component CSS |
| shadcn-svelte + bits-ui | Copy-paste components in `src/lib/components/ui/`, yours to edit |
| `svelte-sonner` | Toasts, through `notify()` in `src/lib/toast.ts` |
| `@hey-api/openapi-ts` | Typed API client in `src/lib/api/`, made from `web/openapi/` by `bun run gen` |

## Change the look

Everything is in `src/app.css`: the accent is `--primary` (and `--ring`), the corner radius `--radius`, the font `--font-sans` plus the import at the top, the cull decision colors `--d-*`, and the photo viewer's background `--stage`. Light and dark follow the OS until you use the toggle.

## Add things

- **A shadcn component:** `bunx shadcn-svelte@latest add dialog`.
- **Shared UI:** look in `src/lib/components/` first. A piece used on more than one screen goes there; the rest stays in its feature's folder.
- **A page:** `src/routes/.../+page.svelte`, made of a `PageShell`, a `PageHeader` and feature components. Owner pages go under `(owner)/`, which checks the login.
- **An API call:** in the feature's `api.ts`, through the generated client.
- **A test:** `bun test` can't compile runes, so a rule that is easy to get wrong goes in a plain `.ts` file with a `*.test.ts` beside it, and the `.svelte.ts` class stays thin.

## Traps

- A `Button` with `href` loses its `href` while `disabled`, so a download link must not disable itself in its own click.
- bits-ui's `AlertDialog.Cancel` has no default `type`, so inside a `<form>` it submits. Set `type="button"`, as `ConfirmDialog` does.
- Shortcuts are off while an overlay is open, which `cull/keyboard.ts` finds by `data-slot$="-content"` and `data-state="open"`. Keep that `data-slot` on new overlays.

## Content security policy

The build allows only same-origin scripts, styles, images and requests, so add packages instead of using a CDN. The dev server doesn't apply the hub's headers: try new overlays in the built app too, and watch the browser console for violations.

## Motion

Short (150 to 200 ms), opacity and transform only, and never on every keypress while culling. Use `appear` and `rise` from `src/lib/motion.ts`, which honor `prefers-reduced-motion`.

## Shortcuts

`BINDINGS` in `cull/keyboard.ts` is the one list of cull shortcuts: the key handler, the `?` dialog and a test for clashing keys all read it. The letters come from `DECISIONS` (`cull/labels.ts`) and `KEY` (`cull/keyboard.ts`), so a button and its key can't differ, and `choices()` in `cull/labels.ts` gives the decision buttons for any set of photos.

A button that is only a place to click carries `data-cursor-surface`, so Enter and Space still reach the shortcuts.

## Cull state and edits

- `Cull` (`cull/cull.svelte.ts`) holds the screen's state; components read it and only its methods change it.
- Move the cursor through `goTo`, `move` or `moveRow`, and open or close the loupe through `openLoupe` and `closeLoupe`. The grid walks one id per tile, the loupe every photo.
- Every request that changes photos runs inside `LoadGate.edit` (`cull/load-gate.ts`), which drops a list read that could pre-date the edit. `Cull.change` does that and records the undo.
- Sharing is staged and applied separately, so one click can't publish an event unreviewed.
- Apply is disabled until the plan on screen includes your last edit.
- Only the grid knows its rows, so `CullGrid` sets `Cull.rowFinder`. Don't compute rows from a column count.

## Full-screen viewers

The cull loupe and the guest photo viewer share `lib/viewer/`: focus, the Back button, swipes, preloading and zoom. The loupe is not a bits-ui dialog, because toasts, the staged-share bar and the Export dialog must stay usable above it. Mark anything else that must with `data-keep-interactive`.

## Long operations

Start one through `fileOps.start` (`trash/ops.svelte.ts`) and never await its end in a component. The hub [keeps its progress](storage.md#one-operation-at-a-time); reload data in `fileOps.onFinish`.

## Remembering your place

A reload keeps where you were through `lib/session.ts`, which uses `sessionStorage`, so two tabs never overwrite each other. Add new memory the way `cull/resume.ts`, `settings/draft.ts` and `importer/choices.ts` do: a pure parser that treats anything unexpected as no memory, and a test.
