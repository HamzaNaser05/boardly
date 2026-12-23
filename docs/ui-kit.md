# UI kit

The tools, colors, font and components the Boardly frontend (`apps/web`) is built with. The decision and its reasons are in [ADR 0015](adr/0015-ui-kit-tailwind-shadcn.md). The look was approved first as clickable mockups (style guide, log-in, dashboard, board, card, settings).

## The pieces

| Piece | What it is | Why |
|---|---|---|
| **Tailwind CSS v4** | Styling with small classes on each element, e.g. `px-4 text-sm`. Added through its Vite plugin. | No separate CSS file per component. |
| **shadcn/ui** | Ready-made components whose code is **copied into our repo** (`src/components/ui/`). We own and can change it. | Accessible components without writing them from scratch. |
| **Radix UI** (`radix-ui`) | The behavior under shadcn: keyboard use, focus, screen readers. | NFR-UX-01 (WCAG 2.2 AA, visible keyboard focus). |
| **lucide-react** | The icon set (e.g. the X in the dialog). | One consistent icon style. |
| **sonner** | Toasts: small messages in the bottom-right corner after an action (see "Messages after an action" below). The shadcn "Sonner" component wraps it. | Feedback that does not move the page. |
| **class-variance-authority** | Defines style variants, e.g. a button's `default`, `outline`, `destructive`. | Used inside each component. |
| **clsx + tailwind-merge** | `cn()` in `src/lib/utils.ts` joins class names. When two Tailwind classes clash, the last wins. | Lets a page change a component with `className`. |
| **Inter** (`@fontsource-variable/inter`) | The font, served by the app itself. | No request to Google, works offline. |
| **tw-animate-css, shadcn** (dev only) | Animation classes and base styles that `index.css` imports at build time. | Dialog and select open and close smoothly. |

## Colors

All colors are CSS variables in `src/index.css`: one set for light mode, one under the class `dark`. Components use the **names** (`bg-primary`, `text-muted-foreground`, ...), never a raw color, so dark mode works everywhere.

| Name | Light | Dark | Used for |
|---|---|---|---|
| `background` | `#f1f5f9` | `#0b1120` | The page |
| `foreground` | `#0f172a` | `#f1f5f9` | Normal text |
| `card` / `popover` | `#ffffff` | `#151e2e` | Cards, dialogs, menus |
| `primary` | `#2563eb` | `#2563eb` | The brand blue: main buttons (white text) |
| `secondary` | `#e2e8f0` | `#1c2739` | Secondary buttons |
| `muted` | `#f8fafc` | `#1c2739` | Quiet backgrounds (e.g. lists on a board) |
| `muted-foreground` | `#475569` | `#a3b2c7` | Softer text |
| `accent` / `accent-foreground` | `#dbeafe` / `#1e40af` | `#1e3a8a` / `#dbeafe` | Soft blue: badges, initials circles, hover and selected |
| `destructive` | `#b91c1c` | `#f87171` | Delete and errors |
| `success` | `#15803d` | `#4ade80` | The "Live" dot |
| `warning` / `warning-foreground` | `#fef3c7` / `#78350f` | `#3b2f0f` / `#fcd34d` | The "email not verified" banner, "Connection lost" on a board |
| `border` | `#e2e8f0` | `#2b3a52` | Lines between things |
| `input` | `#7c8aa0` | `#66789a` | The border of fields and outline buttons. Darker on purpose, so it is easy to see (WCAG). |
| `ring` | `#3b82f6` | `#3b82f6` | The focus outline |

- **Radius:** `--radius` is 0.625rem (10px). `rounded-md` is about 8px (buttons, fields), `rounded-xl` about 14px (cards).
- **Text on blue:** white on `#2563eb` passes the AA contrast rule. Do not put light-blue text on the blue.
- Never tell things apart by color alone. The "Live" dot always comes with the word "Live".

## Components in the project

All are in `src/components/ui/`. Import them with the `@/` shortcut, e.g. `import { Button } from '@/components/ui/button'`.

| Component | Variants and parts | Where it is used (planned) |
|---|---|---|
| `Button` | `default`, `outline`, `secondary`, `ghost`, `destructive`, `link`; sizes `default` (40px high), `xs`, `sm`, `lg`, `icon`. The mouse shows a hand over it, and over menu and dropdown items: this is set in the component, so do not add `cursor-pointer` again | Everywhere |
| `Input`, `Textarea`, `Label` | Always pair a `Label` (with `htmlFor`) and a field | Forms, card modal |
| `Select` | `SelectTrigger`, `SelectContent`, `SelectItem`, `SelectValue` | Settings (theme, time zone, date format, sort) and moving a card, through `OptionSelect` in `src/components/`; the role of a member or an invitation |
| `Card` | `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` | Log-in form, dashboard boards, settings sections |
| `Badge` | `default` (soft blue), `solid`, `warning`, `secondary`, `destructive`, `outline` | Roles (Owner, Admin, Editor, Viewer), due dates, "Not verified" |
| `Avatar` | `AvatarFallback` with the initials. For a user, use `UserAvatar` (`src/components/`): it adds the initials and the full name as the label | Members, presence (see the rule below) |
| `Alert` | `AlertTitle`, `AlertDescription` | Banners, error messages |
| `Dialog` | `DialogTrigger`, `DialogContent`, `DialogHeader`, `DialogTitle`, `DialogDescription`, `DialogFooter` | Every window. `DialogContent` has two sizes: `large` (the standard, nothing to add) for windows to read or fill in, and `size="small"` for a short question like "Log out?" |
| `DropdownMenu` | `DropdownMenuTrigger`, `DropdownMenuContent`, `DropdownMenuItem` (`default`, `destructive`), `DropdownMenuCheckboxItem` (on or off, with a check mark) | The "..." menus of the board, a list and a card; choosing who is assigned to a card |
| `Toaster` (sonner) | `Toaster` is mounted once, in `App.tsx` (as `AppToaster`). Pages call `notifySuccess` and `notifyError` from `src/lib/notify.ts`. | "Saved" and server errors after an action |
| `Checkbox` | Always with a `Label` (`htmlFor`) | The groups of a user, the permissions of a group |
| `ConfirmContent` | What is inside an "are you sure?" window (`src/components/`): title, text, Cancel and a red button. It can hold a field to fill in first | Removing a member, leaving a board, deactivating or deleting an account, deleting a group |
| `SearchField` | A search box with a magnifying glass (`src/components/`). Its label is also the hint inside the box | The dashboard, the admin list of users |
| `Skeleton` | A grey pulsing block. Wrap the blocks in `LoadingPlaceholder` (`src/components/`), which adds `role="status"` and the words "Loading..." for screen readers | Placeholders while data loads (Settings cards, the dashboard, the board) |

They are used by the real pages, for example the sign-up and log-in forms in `src/features/auth/`. Run `npm run dev` and open http://localhost:5173/login to see Input, Label, Button and Alert in use. There is no separate demo page: the other components appear on the pages that need them.

### Add another component

```bash
npx shadcn@latest add <name>
```

Then, in the new file, change `import { cn } from "cn"` to `import { cn } from "@/lib/utils"` (the command adds a newer `cn` package that we do not use), run `npm run format`, and check the file for hard-coded colors. If `package.json` got a `cn` entry, run `npm uninstall cn`. The same for any other package the command adds that we do not use (for `sonner` it added `next-themes`, which we removed).

Parts we may need later: tooltip.

## Loading states

- While data loads, show a **skeleton** with the **same shape and size** as the finished content, so nothing on the page jumps when the data arrives (NFR-UX-03). Example: `ProfileSkeleton` and `PreferencesSkeleton` in `src/features/settings/`, built from `Skeleton` blocks inside `LoadingPlaceholder`.
- Take the heights from the real components (input 40 px, dropdown 40 px, button 40 px, label 14 px) and check in the browser that the loading and loaded heights match.
- Where the finished size depends on the data (the Account card is taller for a user who is not verified), the skeleton matches the common case.
- A page-wide wait (the app is checking the session) uses `LoadingScreen` instead.

## Messages after an action

- **Toast** (`notifySuccess`, `notifyError` in `src/lib/notify.ts`) for the result of something the user did: "Name saved.", "Settings saved.", "Email sent. Check your inbox.", or a server error such as "Please wait a minute before asking for another email."
  - A success toast goes away by itself. Every change made on a board shows one: "Card moved.", "Due date saved.", "Assigned to Sara Ali."
  - An error toast stays until the user closes it (it has a close button). The message is also its id, so the same error shown twice replaces itself and does not pile up.
  - An info toast (`notifyInfo`) also stays. It is for something the user did not do and could miss: "This board was deleted."
  - A toast can be closed while a dialog is open. A click on it does not close the card window.
- **Under the field** for a rule the user must fix in a form ("Enter your name."). It stays visible while they fix it, and the field points to it (`aria-describedby`).
- **In the page** (an `Alert`) for things that are part of the page: a failed load, or an error inside a form that has no field to point at (log-in, sign-up) or inside a dialog (log out).
- The toast colors follow the app's theme: `AppToaster` passes the user's theme to the `Toaster`. In tests, `renderWithQuery` already includes a `Toaster`, and the test setup clears toasts after each test.

## Rules for building screens

1. **Use the components and the color names.** No hex colors and no `dark:` variants in pages: the variables already switch.
2. **Real elements.** Buttons are `<button>`, links are `<a>`/`Link`, every field has a `Label`. Icon-only buttons need an `aria-label`.
3. **Visible focus.** Do not remove the focus outline. Check each new screen with the Tab key.
4. **Text only.** User text (titles, descriptions, comments) is plain text: React escapes it, so never render it as HTML.
5. **Every page has loading, empty and error states** (NFR-UX-03).
6. **Usable from 768px wide** (NFR-UX-02).
7. **Dates on screen** follow the user's date format and time zone settings. Emails always use UTC and a date like "Dec 19, 2026".

## Initials, not photos

Users are shown as a circle with their initials. There are no photo avatars.

- Two or more words: the first letter of the first name and the first letter of the last name, in capitals. "Hamza Naser" becomes **HN**.
- One word: its first and last letter, in capitals. "Sara" becomes **SA**.

This is built by one small helper, `getInitials(displayName)` in `src/lib/initials.ts`, with its tests in `src/lib/initials.test.ts`. A one-letter name gives the letter twice ("A" becomes AA), and an empty name gives no letters.

## Dark mode

Dark mode is on when `<html>` has the class `dark`.

- `src/lib/theme.ts`: `applyTheme('light' | 'dark' | 'system')`.
- `src/hooks/useTheme.ts`: call `useTheme(theme)` once near the top of the app. With `'system'` it also follows the device when the user changes it.
- `src/features/settings/ThemeSync.tsx` is that one call (it sits in `App.tsx`). It reads the theme from the user's settings (FR-SET-02) and applies it as soon as they are loaded or saved. When nobody is logged in, the app follows the device (`'system'`).
- Known: the settings come from the API after the page loads, so a user with the dark theme can see a short light flash on a reload.

## Not in the interface on purpose

Card labels, notifications, board backgrounds and photo avatars (see the out-of-scope list in [requirements](requirements.md)).
