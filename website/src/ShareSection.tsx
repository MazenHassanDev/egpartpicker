import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useHref } from 'react-router'
import { type Build, shareBuild } from './api'
import { CATEGORIES } from './catalog'
import { type Chosen, idsIn } from './chosen'
import { Loading } from './pages/status'

/** Creates a link to the Build as it is now. */
export function ShareSection({ chosen, build }: { chosen: Chosen; build: Build }) {
  const { t } = useTranslation()
  const [link, setLink] = useState<'none' | 'creating' | 'failed' | { id: string }>('none')
  const lostPart = CATEGORIES.some(
    (category) =>
      idsIn(chosen, category).length > 0 && [build.parts[category]].flat().includes(null),
  )

  async function create() {
    setLink('creating')
    const id = await shareBuild(chosen)
    setLink(id === null ? 'failed' : { id })
  }

  return (
    <section aria-labelledby="share">
      <h2 id="share">{t('share.title')}</h2>
      {lostPart ? (
        <p>{t('share.lost_part')}</p>
      ) : typeof link === 'object' ? (
        <SharedLink id={link.id} />
      ) : (
        <>
          <p>{t('share.intro')}</p>
          <button type="button" disabled={link === 'creating'} onClick={create}>
            {t('share.create')}
          </button>
          {link === 'creating' && <Loading />}
          {link === 'failed' && <p role="alert">{t('share.failed')}</p>}
        </>
      )}
    </section>
  )
}

function SharedLink({ id }: { id: string }) {
  const { t } = useTranslation()
  const [copy, setCopy] = useState<'none' | 'copied' | 'failed'>('none')
  const address = new URL(useHref(`/builds/${id}`), window.location.origin).href

  async function copyAddress() {
    try {
      await navigator.clipboard.writeText(address)
      setCopy('copied')
    } catch {
      // Refused by the visitor, or missing because the page did not come over HTTPS.
      setCopy('failed')
    }
  }

  return (
    <>
      <p>
        <a href={address}>
          <bdi>{address}</bdi>
        </a>
      </p>
      <button type="button" onClick={copyAddress}>
        {t('share.copy')}
      </button>
      {copy === 'copied' && <p role="status">{t('share.copied')}</p>}
      {copy === 'failed' && <p role="alert">{t('share.copy_failed')}</p>}
    </>
  )
}
