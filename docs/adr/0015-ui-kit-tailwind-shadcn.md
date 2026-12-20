# ADR 0015: Tailwind CSS and shadcn/ui for the interface

- Status: Accepted
- Date: 2026-12-19

## Context

The frontend needs buttons, fields, dialogs, menus and a light and a dark mode (FR-SET-02), and the core flows must meet WCAG 2.2 AA with visible keyboard focus (NFR-UX-01). Writing accessible dialogs and selects from scratch would take a long time and is easy to get wrong. The design was checked first as clickable mockups (Inter font, one blue, light and dark), so the choice is based on a look Hamza approved.

## Decision

- **Tailwind CSS (v4)** for styling: small utility classes on each element, through its Vite plugin. No separate CSS files for components.
- **shadcn/ui** for the components. A command copies the component code into `src/components/ui/`, so the code is in our repo and we own it. They are built on **Radix UI**, which handles keyboard use, focus and screen readers. Icons come from **lucide-react**.
- **Colors, radius and font** are CSS variables in `src/index.css` (`--primary`, `--background`, ...), one set for light and one under the class `dark`. Components use the names (`bg-primary`), never raw colors, so dark mode works everywhere.
- **Font: Inter**, installed as the npm package `@fontsource-variable/inter` and served by the app itself: no request to Google, and it works offline.
- **Class merging** uses `clsx` and `tailwind-merge` in `src/lib/utils.ts` (`cn()`), the plain and well-known pair. The shadcn command now adds a newer compiled package called `cn` instead; we removed it to keep the code easy to read and explain.
- **Brand blue** is `#2563eb`, the same as in the emails. Fields get a darker border than other lines so they are easy to see (WCAG non-text contrast).
- **Dark mode** is on when `<html>` has the class `dark` (`src/lib/theme.ts`, `src/hooks/useTheme.ts`). The value comes from the user's settings later (FR-SET-02).
- We only copy the components we need. More are added with `npx shadcn@latest add <name>`.

## Consequences

We get accessible components and a consistent look quickly, and every component file is code we can read and change. The cost is more packages (Radix, lucide-react, class-variance-authority, clsx, tailwind-merge) and about a dozen generated files in the repo. A few lines of the generated files were changed on purpose (button and input sizes, the badge and avatar colors, the outline button border) to match the mockups. ESLint's "fast refresh" rule is off inside `src/components/ui/`, because those files export a component together with its style variants.

## Update, 2026-12-20: toasts

Success and server-error messages after an action (saved, email sent, too many requests) are shown as toasts with **sonner**, through shadcn's Sonner component, in `src/lib/notify.ts`. Rules a user must fix in a form stay under the field. The generated component asked for the `next-themes` package to know the theme; we removed it and pass the user's own theme setting instead, as we did for `cn`.
