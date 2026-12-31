import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useProduct } from '../api'
import { BuildButton } from '../BuildButtons'
import { CATALOG, chipsetAddress, fullName } from '../catalog'
import { Offers } from '../Offers'
import { SpecValue } from '../SpecValue'
import { isolated } from '../Verdicts'
import { NoData } from './status'

export function ProductPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const result = useProduct(id)

  if (result.status !== 'loaded') return <NoData status={result.status} />

  const product = result.data
  return (
    <>
      <Link to={`/categories/${product.category}`}>{t(`category.${product.category}`)}</Link>
      <h1>
        <bdi>{fullName(product)}</bdi>
      </h1>
      <BuildButton product={product} />
      {product.category === 'graphics_card' && product.specs.chipset && (
        <p>
          <Link to={chipsetAddress(product.specs.chipset)}>
            {t('product.same_chipset', { chipset: isolated(product.specs.chipset) })}
          </Link>
        </p>
      )}
      <h2>{t('offer.title')}</h2>
      <Offers offers={product.offers} />
      <h2>{t('product.specs')}</h2>
      <dl className="specs">
        <div>
          <dt>{t('product.part_number')}</dt>
          <dd>
            <bdi>{product.part_number}</bdi>
          </dd>
        </div>
        {CATALOG[product.category].specs.map((name) => (
          <div key={name}>
            <dt>{t(`spec.${name}`)}</dt>
            <dd>
              <SpecValue product={product} name={name} />
            </dd>
          </div>
        ))}
      </dl>
    </>
  )
}
