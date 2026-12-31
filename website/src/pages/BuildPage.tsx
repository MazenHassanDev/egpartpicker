import { useTranslation } from 'react-i18next'
import { useBuild } from '../api'
import { BuildDetails } from '../BuildDetails'
import { isEmpty, useChosen } from '../chosen'
import { ShareSection } from '../ShareSection'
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
          <BuildDetails build={build.data} chosen={chosen} isEditable />
          {!isEmpty(chosen) && <ShareSection chosen={chosen} build={build.data} />}
        </>
      )}
    </>
  )
}
