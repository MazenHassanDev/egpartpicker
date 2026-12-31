import { useTranslation } from 'react-i18next'
import { Link, NavLink, Route, Routes } from 'react-router'
import { CATEGORIES } from './catalog'
import { BuildPage } from './pages/BuildPage'
import { CategoryPage } from './pages/CategoryPage'
import { HomePage } from './pages/HomePage'
import { ProductPage } from './pages/ProductPage'
import { SharedBuildPage } from './pages/SharedBuildPage'
import { NotFound } from './pages/status'

export function App() {
  const { t } = useTranslation()

  return (
    <>
      <title>{t('site.name')}</title>
      <header className="site-header">
        <Link to="/" className="site-name">
          {t('site.name')}
        </Link>
        <nav aria-label={t('site.categories')}>
          {CATEGORIES.map((category) => (
            <NavLink key={category} to={`/categories/${category}`}>
              {t(`category.${category}`)}
            </NavLink>
          ))}
        </nav>
        <NavLink to="/build" className="build-link">
          {t('build.title')}
        </NavLink>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/categories/:category" element={<CategoryPage />} />
          <Route path="/build" element={<BuildPage />} />
          <Route path="/builds/:id" element={<SharedBuildPage />} />
          <Route path="/products/:id" element={<ProductPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </>
  )
}
