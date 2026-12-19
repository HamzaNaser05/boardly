// ESLint settings: finds bugs and bad patterns in the frontend code.
import js from '@eslint/js'
import prettier from 'eslint-config-prettier'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import { defineConfig, globalIgnores } from 'eslint/config'
import globals from 'globals'
import tseslint from 'typescript-eslint'

export default defineConfig([
  // Build output is generated, so it is not checked.
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Basic JavaScript rules
      js.configs.recommended,
      // TypeScript rules that use type information, e.g. a forgotten `await`
      tseslint.configs.recommendedTypeChecked,
      // The rules of hooks: call hooks only at the top of a component
      reactHooks.configs.flat.recommended,
      // Keeps instant reload working while developing
      reactRefresh.configs.vite,
      // Turns off style rules, because Prettier handles formatting (must be last)
      prettier,
    ],
    languageOptions: {
      globals: globals.browser,
      parserOptions: {
        // Lets ESLint read our tsconfig files to get type information
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },
  {
    // The shadcn/ui files export a component and its style variants together (for example
    // Button and buttonVariants). That is how the kit is built, so this rule is off here.
    files: ['src/components/ui/**'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
])
