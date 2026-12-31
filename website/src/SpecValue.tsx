import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Product, SpecData, SpecName } from './api'
import { chipsetAddress } from './catalog'

export function SpecValue({ product, name }: { product: Product; name: SpecName }) {
  const { t, i18n } = useTranslation()
  const specs: Partial<Record<SpecName, SpecData>> = product.specs
  const value = specs[name] ?? null

  if (product.category === 'cooler') {
    const type = product.specs.cooler_type
    if (name === 'cooler_type' && type) return t(`spec_value.cooler_type.${type}`)
    // This type of cooler has no such size, which is not the same as nobody knowing it.
    if (
      (name === 'height_mm' && type === 'liquid') ||
      (name === 'radiator_mm' && type === 'air')
    ) {
      return <span className="not-known">{t('spec_value.does_not_apply')}</span>
    }
  }
  if (value === null) return <span className="not-known">{t('spec_value.not_known')}</span>
  if (typeof value === 'boolean') return t(value ? 'spec_value.yes' : 'spec_value.no')
  if (Array.isArray(value)) {
    return <bdi>{new Intl.ListFormat(i18n.language, { type: 'unit' }).format(value)}</bdi>
  }
  if (name.startsWith('max_radiator_') && value === 0) return t('spec_value.none_fits')
  if (name === 'chipset' && typeof value === 'string') {
    return (
      <Link to={chipsetAddress(value)}>
        <bdi>{value}</bdi>
      </Link>
    )
  }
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
  if (name.endsWith('_mm')) return t('spec_value.millimetres', { amount: format(value) })
  return format(value)
}
