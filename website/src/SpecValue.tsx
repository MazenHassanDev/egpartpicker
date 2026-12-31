import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Product, SpecName } from './api'
import { chipsetAddress, doesNotApply, specOf } from './catalog'

export function SpecValue({ product, name }: { product: Product; name: SpecName }) {
  const { t, i18n } = useTranslation()
  const specText = useSpecText()
  const value = specOf(product, name)

  if (doesNotApply(product, name)) {
    return <span className="not-known">{t('spec_value.does_not_apply')}</span>
  }
  if (value === null) return <span className="not-known">{t('spec_value.not_known')}</span>
  if (Array.isArray(value)) {
    return <bdi>{new Intl.ListFormat(i18n.language, { type: 'unit' }).format(value)}</bdi>
  }

  // Isolated so that "5.1 GHz" is not reordered to "GHz 5.1" on a right-to-left page.
  const text = <bdi>{specText(name, value)}</bdi>
  return name === 'chipset' ? <Link to={chipsetAddress(String(value))}>{text}</Link> : text
}

/** Puts one value of a spec in words, for where only text fits. */
export function useSpecText() {
  const { t, i18n } = useTranslation()
  return (name: SpecName, value: string | number | boolean) => {
    if (typeof value === 'boolean') return t(value ? 'spec_value.yes' : 'spec_value.no')
    if (typeof value === 'number') {
      if (name.startsWith('max_radiator_') && value === 0) return t('spec_value.none_fits')
      return withUnit(name, value, t, i18n.language)
    }
    if (name === 'cooler_type' && (value === 'air' || value === 'liquid')) {
      return t(`spec_value.cooler_type.${value}`)
    }
    return value
  }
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
