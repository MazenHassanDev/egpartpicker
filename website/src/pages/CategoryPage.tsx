import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { type Category, type Product, useProducts } from '../api'
import { BuildButton } from '../BuildButtons'
import { CATALOG, fullName, isCategory } from '../catalog'
import { useChosen } from '../chosen'
import { cheapestOffer, NOT_KNOWN, useFinding } from '../finding'
import { FindControls } from '../FindControls'
import { CountedPrice } from '../Offers'
import { SpecValue } from '../SpecValue'
import { isolated, OutcomeLabel, Reason } from '../Verdicts'
import { NoData, NotFound } from './status'

export function CategoryPage() {
  const { category } = useParams()
  return isCategory(category) ? <ProductList category={category} /> : <NotFound />
}

function ProductList({ category }: { category: Category }) {
  const { t } = useTranslation()
  const products = useProducts(category, useChosen())
  const chipset = useFinding(category).wantedOf('chipset')

  return (
    <>
      <h1>
        {chipset === '' || chipset === NOT_KNOWN
          ? t(`category.${category}`)
          : t('category.with_chipset', { chipset: isolated(chipset) })}
      </h1>
      {products.status !== 'loaded' ? (
        <NoData status={products.status} />
      ) : products.data.length === 0 ? (
        <p>{t('category.empty')}</p>
      ) : (
        <ProductChoice category={category} products={products.data} />
      )}
    </>
  )
}

function ProductChoice({ category, products }: { category: Category; products: Product[] }) {
  const { t } = useTranslation()
  const [showsIncompatible, setShowsIncompatible] = useState(false)
  const finding = useFinding(category)
  const found = finding.find(products)
  const notIncompatible = found.filter((product) => product.compatibility?.outcome !== 'incompatible')
  const incompatibleCount = found.length - notIncompatible.length
  const shown = showsIncompatible ? found : notIncompatible

  return (
    <>
      <FindControls category={category} products={products} finding={finding} />
      {incompatibleCount > 0 && (
        <label className="reveal">
          <input
            type="checkbox"
            checked={showsIncompatible}
            onChange={(event) => setShowsIncompatible(event.target.checked)}
          />
          {t('category.show_incompatible', { amount: incompatibleCount })}
        </label>
      )}
      {found.length === 0 ? (
        <p>{t('finding.nothing_matches')}</p>
      ) : shown.length === 0 ? (
        <p>{t(finding.isNarrowed ? 'finding.nothing_matching_works' : 'category.nothing_works')}</p>
      ) : (
        <ProductTable category={category} products={shown} />
      )}
    </>
  )
}

function ProductTable({ category, products }: { category: Category; products: Product[] }) {
  const { t } = useTranslation()
  const { summary } = CATALOG[category]
  const isJudged = products.some((product) => product.compatibility)

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">{t('category.product')}</th>
            <th scope="col">{t('product.part_number')}</th>
            {summary.map((name) => (
              <th key={name} scope="col">
                {t(`spec.${name}`)}
              </th>
            ))}
            <th scope="col">{t('offer.price')}</th>
            {isJudged && <th scope="col">{t('build.compatibility')}</th>}
            <th scope="col">{t('build.title')}</th>
          </tr>
        </thead>
        <tbody>
          {products.map((product) => (
            <tr key={product.id}>
              <th scope="row">
                <Link to={`/products/${product.id}`}>
                  <bdi>{fullName(product)}</bdi>
                </Link>
              </th>
              <td>
                <bdi>{product.part_number}</bdi>
              </td>
              {summary.map((name) => (
                <td key={name}>
                  <SpecValue product={product} name={name} />
                </td>
              ))}
              <td>
                <CountedPrice product={product} offer={cheapestOffer(product)} />
              </td>
              {isJudged && (
                <td>
                  <ProductCompatibility product={product} />
                </td>
              )}
              <td>
                <BuildButton product={product} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The Product's Outcome with the Build, and every concern. If it is Incompatible, only why. */
function ProductCompatibility({ product: { compatibility } }: { product: Product }) {
  if (!compatibility) return null
  const { outcome, verdicts } = compatibility
  const concerns = verdicts.filter((verdict) =>
    outcome === 'incompatible'
      ? verdict.outcome === 'incompatible'
      : verdict.outcome !== 'compatible',
  )
  return (
    <>
      <OutcomeLabel outcome={outcome} />
      {concerns.map((verdict) => (
        <p key={verdict.rule}>
          <Reason verdict={verdict} />
        </p>
      ))}
    </>
  )
}
