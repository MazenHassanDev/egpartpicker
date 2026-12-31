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
import { RemoveButton } from '../BuildButtons'
import { allowsSeveral, CATEGORIES, fullName } from '../catalog'
import { idsIn, useChosen } from '../chosen'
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
            <PartSection
              key={category}
              category={category}
              ids={idsIn(chosen, category)}
              products={[build.data.parts[category]].flat()}
              offers={[build.data.price.offers[category]].flat()}
            />
          ))}
          <MissingSection missing={build.data.missing} />
          {build.data.reminders.length > 0 && <Reminders reminders={build.data.reminders} />}
          <PriceSection price={build.data.price} />
          <CompatibilitySection compatibility={build.data.compatibility} />
          <NotCheckedSection />
        </>
      )}
    </>
  )
}

type PartSectionProps = {
  category: Category
  /** What is chosen: at most one Product, except for storage drives. */
  ids: number[]
  /** The Product with each id, or null if it no longer exists. */
  products: (Product | null)[]
  /** Where the price of each Product comes from. */
  offers: (Offer | null)[]
}

function PartSection({ category, ids, products, offers }: PartSectionProps) {
  const { t } = useTranslation()
  const heading = `part-${category}`

  return (
    <section className="part" aria-labelledby={heading}>
      <h2 id={heading}>{t(`part.${category}`)}</h2>
      {ids.map((id, index) => (
        // The same drive can be there twice, so an id alone is not unique.
        <Part
          key={`${index}-${id}`}
          category={category}
          id={id}
          product={products[index]}
          offer={offers[index]}
        />
      ))}
      <Link to={`/categories/${category}`}>
        {t(
          ids.length === 0
            ? `build.choose.${category}`
            : allowsSeveral(category)
              ? 'build.add_storage'
              : `build.replace.${category}`,
        )}
      </Link>
    </section>
  )
}

type PartProps = { category: Category; id: number; product: Product | null; offer: Offer | null }

function Part({ category, id, product, offer }: PartProps) {
  const { t } = useTranslation()
  return (
    <div className="chosen">
      {product ? (
        <div>
          <Link to={`/products/${id}`}>
            <bdi>{fullName(product)}</bdi>
          </Link>{' '}
          <bdi>{product.part_number}</bdi>
          <PartPrice product={product} offer={offer} />
        </div>
      ) : (
        <p>{t('build.no_longer_listed')}</p>
      )}
      <RemoveButton
        category={category}
        id={id}
        name={product ? fullName(product) : t(`part.${category}`)}
      />
    </div>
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

function MissingSection({ missing }: { missing: Category[] }) {
  const { t, i18n } = useTranslation()
  const names = missing.map((category) => t(`part.${category}`))
  return (
    <section aria-labelledby="missing">
      <h2 id="missing">{t('build.missing')}</h2>
      <p>
        {names.length === 0
          ? t('build.nothing_missing')
          : new Intl.ListFormat(i18n.language, { type: 'unit' }).format(names)}
      </p>
    </section>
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

const NOT_CHECKED = [
  'memory_height',
  'power_connectors',
  'tested_memory',
  'shared_storage_slots',
  'front_radiator',
] as const

function NotCheckedSection() {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="not-checked">
      <h2 id="not-checked">{t('build.not_checked')}</h2>
      <p>{t('build.check_yourself')}</p>
      <ul>
        {NOT_CHECKED.map((item) => (
          <li key={item}>{t(`not_checked.${item}`)}</li>
        ))}
      </ul>
    </section>
  )
}
