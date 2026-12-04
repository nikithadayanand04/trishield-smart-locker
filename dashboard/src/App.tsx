import { useMemo, useState } from 'react'
import { AccessControls } from './components/AccessControls.tsx'
import { AuditLog } from './components/AuditLog.tsx'
import { LayerStatusCards } from './components/LayerStatusCards.tsx'
import { LockerDoors } from './components/LockerDoors.tsx'
import { SecurityAnalytics } from './components/SecurityAnalytics.tsx'
import { Shell } from './components/Shell.tsx'
import { ThreatAlert } from './components/ThreatAlert.tsx'
import { useLiveAccess } from './hooks/useLiveAccess.ts'
import { generateMockLogs } from './lib/mockData.ts'

function App() {
  const {
    live,
    logs: serverLogs,
    connected,
    startAccess,
    resetAccess,
    refreshLogs,
  } = useLiveAccess()

  const [fallbackLogs] = useState(() => generateMockLogs())

  const logs = serverLogs.length > 0 || connected ? serverLogs : fallbackLogs
  const latest = useMemo(() => (logs.length > 0 ? logs[0] : null), [logs])

  return (
    <Shell>
      <div className="max-w-[1600px] mx-auto space-y-5">
        <AccessControls
          connected={connected}
          statusMessage={live.statusMessage}
          alertMessage={live.alertMessage}
          alertType={live.alertType}
          onStart={startAccess}
          onReset={resetAccess}
        />

        <LayerStatusCards states={live.layers} />

        <LockerDoors doors={live.doors} />

        <ThreatAlert status={live.liveThreat ?? latest?.status ?? null} />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 min-h-[520px]">
          <div className="lg:col-span-2">
            <AuditLog logs={logs} onRefresh={refreshLogs} />
          </div>
          <div>
            <SecurityAnalytics logs={logs} />
          </div>
        </div>
      </div>
    </Shell>
  )
}

export default App
