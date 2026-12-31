import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'
import { useSharedBuild } from '../api'
import { BuildDetails } from '../BuildDetails'
import { type Chosen, chosenIn, isEmpty, isSame, replaceWith, useChosen } from '../chosen'
import { NoData } from './status'

export function SharedBuildPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const build = useSharedBuild(id)
  if (build.status !== 'loaded') return <NoData status={build.status} />

  const chosen = chosenIn(build.data)
  return (
    <>
      <h1>{t('shared.title')}</h1>
      <p>{t('shared.intro')}</p>
      <CopyButton chosen={chosen} />
      <BuildDetails build={build.data} chosen={chosen} isEditable={false} />
    </>
  )
}

/** Makes the shared Build the visitor's own. The shared one stays as it is. */
function CopyButton({ chosen }: { chosen: Chosen }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const own = useChosen()
  const losesOwn = !isEmpty(own) && !isSame(own, chosen)

  return (
    <>
      <button
        type="button"
        aria-describedby={losesOwn ? 'loses-own' : undefined}
        onClick={() => {
          replaceWith(chosen)
          navigate('/build')
        }}
      >
        {t('shared.copy')}
      </button>
      {losesOwn && <p id="loses-own">{t('shared.loses_own')}</p>}
    </>
  )
}
