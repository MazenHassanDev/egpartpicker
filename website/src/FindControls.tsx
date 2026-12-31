import { useTranslation } from 'react-i18next'
import type { Category, Product } from './api'
import { CATALOG, type Filter } from './catalog'
import { choicesFor, NOT_KNOWN, type useFinding } from './finding'
import { useSpecText } from './SpecValue'
import { isolated } from './Verdicts'

type Finding = ReturnType<typeof useFinding>

type Props = {
  category: Category
  /** All of the category's, whatever is being looked for. */
  products: Product[]
  finding: Finding
}

export function FindControls({ category, products, finding }: Props) {
  const { t } = useTranslation()
  return (
    <search className="finding">
      <label>
        {t('finding.search')}
        <input
          type="search"
          value={finding.search}
          onChange={(event) => finding.set('q', event.target.value)}
        />
      </label>
      {CATALOG[category].filters.map((filter) => (
        <SpecFilter key={filter.spec} filter={filter} products={products} finding={finding} />
      ))}
      <label>
        {t('finding.sort')}
        <select
          value={finding.byPrice ? 'price' : ''}
          onChange={(event) => finding.set('sort', event.target.value)}
        >
          <option value="">{t('finding.by_name')}</option>
          <option value="price">{t('finding.by_price')}</option>
        </select>
      </label>
      {finding.isNarrowed && (
        <button type="button" onClick={finding.clear}>
          {t('finding.clear')}
        </button>
      )}
    </search>
  )
}

type SpecFilterProps = { filter: Filter; products: Product[]; finding: Finding }

function SpecFilter({ filter, products, finding }: SpecFilterProps) {
  const { t } = useTranslation()
  const specText = useSpecText()
  // An option holds only text, so characters keep "750 W" in order instead of <bdi>.
  const inOrder = (value: string | number | boolean) => isolated(specText(spec, value))
  const { spec, keeps } = filter
  const { values, someNotKnown } = choicesFor(products, filter)
  const wanted = finding.wantedOf(spec)

  // An old address may ask for what no Product has any more. It still has to show.
  const isGone = wanted !== '' && wanted !== NOT_KNOWN && !values.some((value) => String(value) === wanted)
  const offered = isGone ? [...values, keeps === 'equal' ? wanted : Number(wanted)] : values

  return (
    <label>
      {t(`spec.${spec}`)}
      <select value={wanted} onChange={(event) => finding.set(spec, event.target.value)}>
        <option value="">{t('finding.any')}</option>
        {offered.map((value) => (
          <option key={String(value)} value={String(value)}>
            {keeps === 'equal'
              ? inOrder(value)
              : t(`finding.${keeps}`, { value: inOrder(value) })}
          </option>
        ))}
        {(someNotKnown || wanted === NOT_KNOWN) && (
          <option value={NOT_KNOWN}>{t('spec_value.not_known')}</option>
        )}
      </select>
    </label>
  )
}
