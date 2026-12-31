import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import type { Product, SpecName } from './api'

export function SpecValue({ product, name }: { product: Product; name: SpecName }) {
  const { t, i18n } = useTranslation()
  const specs: Partial<Record<SpecName, string | number | boolean | null>> = product.specs
  const value = specs[name] ?? null

  if (value === null) return <span className="not-known">{t('spec_value.not_known')}</span>
  if (typeof value === 'boolean') return t(value ? 'spec_value.yes' : 'spec_value.no')
  if (typeof value === 'string') return <bdi>{value}</bdi>

  // Isolated so that "5.1 GHz" is not reordered to "GHz 5.1" on a right-to-left page.
  return <bdi>{withUnit(name, value, t, i18n.language)}</bdi>
}

function withUnit(name: SpecName, value: number, t: TFunction, language: string) {
  const format = (amount: number) => amount.toLocaleString(language)
  if (name.endsWith('_mhz')) return t('spec_value.gigahertz', { amount: format(value / 1000) })
  if (name.endsWith('_gb')) return t('spec_value.gigabytes', { amount: format(value) })
  if (name.endsWith('_mts')) return t('spec_value.megatransfers', { amount: format(value) })
  if (name.endsWith('_watts')) return t('spec_value.watts', { amount: format(value) })
  return format(value)
}
