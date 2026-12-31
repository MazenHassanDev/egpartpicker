import { Trans, useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import {
  type BuildPrice,
  type Category,
  type Compatibility,
  type Offer,
  type Product,
  type Reminder,
  useBuild,
} from '../api'
import { BuildButton, RemoveButton } from '../BuildButtons'
import { CATEGORIES, fullName } from '../catalog'
import { useChosen } from '../chosen'
import { Price, Time } from '../Offers'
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
              offer={build.data.price.offers[category]}
              isChosen={chosen[category] !== undefined}
            />
          ))}
          {build.data.reminders.length > 0 && <Reminders reminders={build.data.reminders} />}
          <PriceSection price={build.data.price} />
          <CompatibilitySection compatibility={build.data.compatibility} />
        </>
      )}
    </>
  )
}

type PartProps = {
  category: Category
  product: Product | null
  /** The one its price comes from. */
  offer: Offer | null
  isChosen: boolean
}

function Part({ category, product, offer, isChosen }: PartProps) {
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
          <PartPrice product={product} offer={offer} />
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

function PartPrice({ product, offer }: { product: Product; offer: Offer | null }) {
  const { t } = useTranslation()
  if (!offer) {
    const reason = product.offers.length === 0 ? 'offer.none' : 'build.price.not_in_stock'
    return <p className="not-known">{t(reason)}</p>
  }

  return (
    <p className="part-price">
      <Price amount={offer.price_egp} />
      <bdi>{offer.retailer}</bdi>
      <span>
        <Trans
          i18nKey="build.price.last_checked"
          components={{ time: <Time at={offer.checked_at} /> }}
        />
      </span>
    </p>
  )
}

function Reminders({ reminders }: { reminders: Reminder[] }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="reminders">
      <h2 id="reminders">{t('build.reminders')}</h2>
      {reminders.map((reminder) => (
        <p key={reminder}>{t(`reminder.${reminder}`)}</p>
      ))}
    </section>
  )
}

function PriceSection({ price }: { price: BuildPrice }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="price">
      <h2 id="price">{t('build.price.title')}</h2>
      {price.total_egp !== null ? (
        <>
          <p className="total">
            <Price amount={price.total_egp} />
          </p>
          {price.some_parts_unpriced && <p>{t('build.price.some_parts_unpriced')}</p>}
        </>
      ) : (
        <p>
          {t(
            price.some_parts_unpriced
              ? 'build.price.no_part_priced'
              : 'build.price.nothing_to_price',
          )}
        </p>
      )}
      <p>{t('build.price.without_delivery')}</p>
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
