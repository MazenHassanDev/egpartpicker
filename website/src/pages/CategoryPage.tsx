import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { type Category, type Product, useProducts } from '../api'
import { CATALOG, isCategory } from '../catalog'
import { SpecValue } from '../SpecValue'
import { NoData, NotFound } from './status'

export function CategoryPage() {
  const { category } = useParams()
  return isCategory(category) ? <ProductList category={category} /> : <NotFound />
}

function ProductList({ category }: { category: Category }) {
  const { t } = useTranslation()
  const products = useProducts(category)

  return (
    <>
      <h1>{t(`category.${category}`)}</h1>
      {products.status !== 'loaded' ? (
        <NoData status={products.status} />
      ) : products.data.length === 0 ? (
        <p>{t('category.empty')}</p>
      ) : (
        <ProductTable category={category} products={products.data} />
      )}
    </>
  )
}

function ProductTable({ category, products }: { category: Category; products: Product[] }) {
  const { t } = useTranslation()
  const { summary } = CATALOG[category]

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
          </tr>
        </thead>
        <tbody>
          {products.map((product) => (
            <tr key={product.id}>
              <th scope="row">
                <Link to={`/products/${product.id}`}>
                  <bdi>{`${product.manufacturer} ${product.name}`}</bdi>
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
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
