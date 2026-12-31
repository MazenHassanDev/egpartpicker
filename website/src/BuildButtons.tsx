import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import type { Category, Product } from './api'
import { allowsSeveral, fullName } from './catalog'
import { add, idsIn, remove, useChosen } from './chosen'

/**
 * Adds the Product to the Build, in place of any other of its category, or removes it. A storage
 * drive is added to the others, and can be added again.
 */
export function BuildButton({ product }: { product: Product }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { category, id } = product
  const name = fullName(product)
  const ids = idsIn(useChosen(), category)
  const isChosen = ids.includes(id)

  const removeButton = isChosen && <RemoveButton category={category} id={id} name={name} />
  if (isChosen && !allowsSeveral(category)) return removeButton

  const action = t(
    isChosen
      ? 'build.add_another'
      : ids.length === 0 || allowsSeveral(category)
        ? 'build.add'
        : 'build.replace_with',
  )
  return (
    <>
      <button
        type="button"
        aria-label={t('build.action_on', { action, name })}
        onClick={() => {
          add(category, id)
          navigate('/build')
        }}
      >
        {action}
      </button>{' '}
      {removeButton}
    </>
  )
}

export function RemoveButton({ category, id, name }: { category: Category; id: number; name: string }) {
  const { t } = useTranslation()
  const action = t('build.remove')
  return (
    <button
      type="button"
      aria-label={t('build.action_on', { action, name })}
      onClick={() => remove(category, id)}
    >
      {action}
    </button>
  )
}
