import i18next from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from './locales/en.json'

declare module 'i18next' {
  interface CustomTypeOptions {
    resources: { translation: typeof en }
  }
}

// Screens are laid out with logical CSS properties, so setting `dir` is all it takes to mirror them.
i18next.on('languageChanged', (language) => {
  document.documentElement.lang = language
  document.documentElement.dir = i18next.dir(language)
})

i18next.use(initReactI18next).init({
  lng: 'en',
  fallbackLng: 'en',
  resources: { en: { translation: en } },
  initAsync: false,
  interpolation: { escapeValue: false }, // React already escapes.
})
