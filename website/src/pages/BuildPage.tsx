import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { type Category, type Compatibility, type Product, useBuild } from '../api'
import { BuildButton, RemoveButton } from '../BuildButtons'
import { CATEGORIES, fullName } from '../catalog'
import { useChosen } from '../chosen'
import { OutcomeLabel, Reason } from '../Verdicts'
import { NoData } from './status'

export function BuildPage() {
  const { t } = useTranslation()
  const chosen = useChosen()
  const build = useBuild(chosen)

  return (
    <>
      <h1>{t('build.title')}</h1>
      {build.status !== 'loaded' ? (
        <NoData status={build.status} />
      ) : (
        <>
          {CATEGORIES.map((category) => (
            <Part
              key={category}
              category={category}
              product={build.data.parts[category]}
              isChosen={chosen[category] !== undefined}
            />
          ))}
          <CompatibilitySection compatibility={build.data.compatibility} />
        </>
      )}
    </>
  )
}

type PartProps = { category: Category; product: Product | null; isChosen: boolean }

function Part({ category, product, isChosen }: PartProps) {
  const { t } = useTranslation()
  const name = t(`part.${category}`)
  const heading = `part-${category}`

  return (
    <section className="part" aria-labelledby={heading}>
      <h2 id={heading}>{name}</h2>
      {product && (
        <>
          <Link to={`/products/${product.id}`}>
            <bdi>{fullName(product)}</bdi>
          </Link>{' '}
          <bdi>{product.part_number}</bdi>
        </>
      )}
      {!product && isChosen && <p>{t('build.no_longer_listed')}</p>}
      <div className="actions">
        <Link to={`/categories/${category}`}>
          {t(isChosen ? `build.replace.${category}` : `build.choose.${category}`)}
        </Link>
        {product ? (
          <BuildButton product={product} />
        ) : (
          isChosen && <RemoveButton category={category} name={name} />
        )}
      </div>
    </section>
  )
}

function CompatibilitySection({ compatibility }: { compatibility: Compatibility | null }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="compatibility">
      <h2 id="compatibility">{t('build.compatibility')}</h2>
      {compatibility === null ? (
        <p>{t('build.nothing_to_check')}</p>
      ) : (
        <>
          <p role="status">
            <OutcomeLabel outcome={compatibility.outcome} />
          </p>
          <dl className="verdicts">
            {compatibility.verdicts.map((verdict) => (
              <div key={verdict.rule}>
                <dt>{t(`rule.${verdict.rule}`)}</dt>
                <dd>
                  <OutcomeLabel outcome={verdict.outcome} />
                  <p>
                    <Reason verdict={verdict} />
                  </p>
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  )
}
