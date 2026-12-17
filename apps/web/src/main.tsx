// Starting point of the frontend: puts the React app into the page.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

const rootElement = document.getElementById('root')
if (rootElement === null) {
  throw new Error('index.html must contain <div id="root"></div>')
}

createRoot(rootElement).render(
  // StrictMode adds extra checks while developing. It does nothing in production.
  <StrictMode>
    <App />
  </StrictMode>,
)
