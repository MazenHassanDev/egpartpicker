import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import type { Category, Product } from './api'
import { choose, useChosen } from './chosen'

export const fullName = (product: Product) => `${product.manufacturer} ${product.name}`

/** Adds the Product to the Build, in place of any other of its category, or removes it. */
export function BuildButton({ product }: { product: Product }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const chosen = useChosen()[product.category]

  if (chosen === product.id) {
    return <RemoveButton category={product.category} name={fullName(product)} />
  }

  const action = t(chosen === undefined ? 'build.add' : 'build.replace_with')
  return (
    <button
      type="button"
      aria-label={t('build.action_on', { action, name: fullName(product) })}
      onClick={() => {
        choose(product.category, product.id)
        navigate('/build')
      }}
    >
      {action}
    </button>
  )
}

export function RemoveButton({ category, name }: { category: Category; name: string }) {
  const { t } = useTranslation()
  const action = t('build.remove')
  return (
    <button
      type="button"
      aria-label={t('build.action_on', { action, name })}
      onClick={() => choose(category, undefined)}
    >
      {action}
    </button>
  )
}
