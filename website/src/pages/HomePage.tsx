import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { CATEGORIES } from '../catalog'

export function HomePage() {
  const { t } = useTranslation()
  return (
    <>
      <h1>{t('site.name')}</h1>
      <p>{t('site.intro')}</p>
      <p>
        <Link to="/build">{t('build.start')}</Link>
      </p>
      <ul className="categories">
        {CATEGORIES.map((category) => (
          <li key={category}>
            <Link to={`/categories/${category}`}>{t(`category.${category}`)}</Link>
          </li>
        ))}
      </ul>
    </>
  )
}
