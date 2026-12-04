import { useCallback, useEffect, useState } from 'react'
import { io, type Socket } from 'socket.io-client'
import { fetchAuditLog } from '../lib/api.ts'
import {
  applyStepEvent,
  initialLiveState,
  resetLiveState,
  startAccessState,
  type LiveAccessState,
  type StepEvent,
} from '../lib/liveAccess.ts'
import type { AccessLog } from '../types.ts'

let socket: Socket | null = null

function getSocket(): Socket {
  if (!socket) {
    socket = io({ transports: ['websocket', 'polling'] })
  }
  return socket
}

export function useLiveAccess() {
  const [live, setLive] = useState<LiveAccessState>(initialLiveState)
  const [logs, setLogs] = useState<AccessLog[]>([])
  const [connected, setConnected] = useState(false)

  const refreshLogs = useCallback(async () => {
    try {
      const rows = await fetchAuditLog()
      setLogs(rows)
    } catch {
      // Backend may be offline during dev without server.py running
    }
  }, [])

  useEffect(() => {
    const s = getSocket()

    const onConnect = () => setConnected(true)
    const onDisconnect = () => setConnected(false)
    const onStep = (event: StepEvent) => {
      setLive((prev) => applyStepEvent(prev, event))
    }
    const onReset = () => setLive(resetLiveState())
    const onAuditRefresh = () => {
      void refreshLogs()
    }

    s.on('connect', onConnect)
    s.on('disconnect', onDisconnect)
    s.on('step', onStep)
    s.on('reset_ok', onReset)
    s.on('audit_refresh', onAuditRefresh)

    void refreshLogs()

    return () => {
      s.off('connect', onConnect)
      s.off('disconnect', onDisconnect)
      s.off('step', onStep)
      s.off('reset_ok', onReset)
      s.off('audit_refresh', onAuditRefresh)
    }
  }, [refreshLogs])

  const startAccess = useCallback(() => {
    setLive(startAccessState())
    getSocket().emit('start_access', {})
  }, [])

  const resetAccess = useCallback(() => {
    getSocket().emit('reset', {})
    setLive(resetLiveState())
  }, [])

  return {
    live,
    logs,
    connected,
    startAccess,
    resetAccess,
    refreshLogs,
  }
}
