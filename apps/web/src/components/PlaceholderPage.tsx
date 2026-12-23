// An empty page that says what will come here. Used until the real pages exist.
import { usePageTitle } from '@/hooks/usePageTitle'

export function PlaceholderPage({
  title,
  note,
}: {
  title: string
  note: string
}) {
  usePageTitle(title)

  return (
    <main className="mx-auto w-full max-w-xl space-y-2 px-6 py-16">
      <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
      <p className="text-muted-foreground">{note}</p>
    </main>
  )
}
