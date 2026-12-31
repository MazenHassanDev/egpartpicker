import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { App } from './App'
import './i18n'
import './styles.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* Applies address changes at once. The search box shows what is in the address, and would
        lose letters typed quickly if React could put them off. */}
    <BrowserRouter useTransitions={false}>
      <App />
    </BrowserRouter>
  </StrictMode>,
)
