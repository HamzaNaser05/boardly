// Light and dark mode (FR-SET-02).
// Dark mode is on when <html> has the class "dark". src/index.css holds the dark colors.

export type Theme = 'light' | 'dark' | 'system'

// The browser answers this question with the device's own setting.
export const DARK_MODE_QUERY = '(prefers-color-scheme: dark)'

export function applyTheme(theme: Theme) {
  const isDark =
    theme === 'dark' ||
    (theme === 'system' && window.matchMedia(DARK_MODE_QUERY).matches)
  document.documentElement.classList.toggle('dark', isDark)
}
