// Shown while the app finds out if the user is still logged in (NFR-UX-03).
export function LoadingScreen() {
  return (
    <main
      role="status"
      className="flex min-h-screen items-center justify-center text-muted-foreground"
    >
      Loading...
    </main>
  )
}
