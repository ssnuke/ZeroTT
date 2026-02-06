import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js'
import { Line, Bar } from 'react-chartjs-2'
import './App.css'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
)

type BotStatus = {
  status: string
  capital: number
  paper_trading: boolean
  version: string
}

type Position = {
  symbol: string
  side: string
  entry_price: number
  current_price: number
  quantity: number
  pnl: number
  time?: string | null
}

type Trade = {
  id: number
  symbol: string
  side: string
  entry: number
  exit: number
  pnl: number
  status: string
  time?: string | null
}

type Metrics = {
  total_return_pct?: number
  win_rate_pct?: number
  sharpe_ratio?: number
  max_drawdown_pct?: number
  total_trades?: number
  profit_factor?: number
}

type BacktestSummary = {
  file: string
  updated_at: string
  total_return_pct?: number
  sharpe_ratio?: number
  max_drawdown_pct?: number
  win_rate_pct?: number
  total_trades?: number
  profit_factor?: number
}

type StreamSnapshot = {
  status: BotStatus | null
  positions: Position[]
  trades: Trade[]
  metrics: Metrics | null
  backtest: BacktestSummary | null
  control?: ControlStatus | null
  bot_logs?: LogEntry[]
  backtest_logs?: LogEntry[]
  timestamp: string
}

type ControlStatus = {
  bot_running: boolean
  bot_pid: number | null
  bot_exit_code: number | null
  backtest_running: boolean
  backtest_pid: number | null
  backtest_exit_code: number | null
}

type LogEntry = {
  time: string
  stream: string
  message: string
}

function App() {
  const API_BASE = useMemo(() => {
    const configured = import.meta.env.VITE_API_BASE
    if (configured && configured.length > 0) return configured
    if (typeof window !== 'undefined') return window.location.origin
    return 'http://localhost:5000'
  }, [])

  const [status, setStatus] = useState<BotStatus | null>(null)
  const [positions, setPositions] = useState<Position[]>([])
  const [trades, setTrades] = useState<Trade[]>([])
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  const [backtest, setBacktest] = useState<BacktestSummary | null>(null)
  const [control, setControl] = useState<ControlStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)
  const [streamStatus, setStreamStatus] = useState<'connected' | 'disconnected'>('disconnected')
  const [backtestSymbol, setBacktestSymbol] = useState('NSE_INDEX|Nifty 50')
  const [backtestDays, setBacktestDays] = useState(30)
  const [activeLogTab, setActiveLogTab] = useState<'bot' | 'backtest'>('bot')
  const [botLogs, setBotLogs] = useState<LogEntry[]>([])
  const [backtestLogs, setBacktestLogs] = useState<LogEntry[]>([])
  const logViewRef = useRef<HTMLDivElement | null>(null)
  const [positionsPage, setPositionsPage] = useState(1)
  const [tradesPage, setTradesPage] = useState(1)

  const fetchAll = async () => {
    try {
      setError(null)
      const [statusRes, positionsRes, tradesRes, metricsRes, backtestRes, controlRes] = await Promise.all([
        fetch(`${API_BASE}/api/status`),
        fetch(`${API_BASE}/api/positions`),
        fetch(`${API_BASE}/api/trades`),
        fetch(`${API_BASE}/api/metrics`),
        fetch(`${API_BASE}/api/backtests/latest`),
        fetch(`${API_BASE}/api/control/status`),
      ])

      if (statusRes.ok) setStatus(await statusRes.json())
      if (positionsRes.ok) setPositions(await positionsRes.json())
      if (tradesRes.ok) setTrades(await tradesRes.json())
      if (metricsRes.ok) setMetrics(await metricsRes.json())
      if (backtestRes.ok) setBacktest(await backtestRes.json())
      if (controlRes.ok) setControl(await controlRes.json())

      if (!statusRes.ok || !positionsRes.ok || !tradesRes.ok || !metricsRes.ok) {
        setError('Some data failed to load. Check backend status.')
      }

      setLastUpdated(new Date())
    } catch (err) {
      setError('Unable to reach backend API.')
    }
  }

  useEffect(() => {
    fetchAll()
    const interval = setInterval(fetchAll, 10000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    const wsBase = API_BASE.replace(/^http/, 'ws')
    const wsUrl = `${wsBase}/ws/stream`
    let socket: WebSocket | null = new WebSocket(wsUrl)

    socket.onopen = () => setStreamStatus('connected')
    socket.onclose = () => setStreamStatus('disconnected')
    socket.onerror = () => setStreamStatus('disconnected')
    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as StreamSnapshot
        if (data.status) setStatus(data.status)
        if (data.positions) setPositions(data.positions)
        if (data.trades) setTrades(data.trades)
        if (data.metrics) setMetrics(data.metrics)
        setBacktest(data.backtest ?? null)
        if (data.control) setControl(data.control)
        if (data.bot_logs) setBotLogs(data.bot_logs)
        if (data.backtest_logs) setBacktestLogs(data.backtest_logs)
        setLastUpdated(new Date())
      } catch {
        // ignore malformed payloads
      }
    }

    return () => {
      socket?.close()
      socket = null
    }
  }, [API_BASE])

  const totalOpenPnl = positions.reduce((acc, p) => acc + (p.pnl || 0), 0)
  const totalTrades = trades.length
  const winRate = metrics?.win_rate_pct
  const totalReturn = metrics?.total_return_pct
  const sharpe = metrics?.sharpe_ratio
  const maxDrawdown = metrics?.max_drawdown_pct

  const formatCurrency = (value?: number | null) => {
    if (value === null || value === undefined || Number.isNaN(value)) return '—'
    return `₹${value.toFixed(2)}`
  }

  const formatPercent = (value?: number | null) => {
    if (value === null || value === undefined || Number.isNaN(value)) return '—'
    return `${value.toFixed(2)}%`
  }

  const handleStartBot = async () => {
    await fetch(`${API_BASE}/api/control/bot/start`, { method: 'POST' })
    fetchAll()
  }

  const handleStopBot = async () => {
    await fetch(`${API_BASE}/api/control/bot/stop`, { method: 'POST' })
    fetchAll()
  }

  const handleRunBacktest = async () => {
    const params = new URLSearchParams()
    if (backtestSymbol) params.set('symbol', backtestSymbol)
    if (backtestDays) params.set('days', `${backtestDays}`)
    await fetch(`${API_BASE}/api/control/backtest/run?${params.toString()}`, { method: 'POST' })
    fetchAll()
  }

  const activeLogs = activeLogTab === 'bot' ? botLogs : backtestLogs
  const pageSize = 10
  const positionsTotalPages = Math.max(1, Math.ceil(positions.length / pageSize))
  const tradesTotalPages = Math.max(1, Math.ceil(trades.length / pageSize))
  const safePositionsPage = Math.min(positionsPage, positionsTotalPages)
  const safeTradesPage = Math.min(tradesPage, tradesTotalPages)

  const recentPositions = positions.slice((safePositionsPage - 1) * pageSize, safePositionsPage * pageSize)
  const recentTrades = trades.slice((safeTradesPage - 1) * pageSize, safeTradesPage * pageSize)

  useEffect(() => {
    if (positionsPage > positionsTotalPages) setPositionsPage(positionsTotalPages)
  }, [positionsPage, positionsTotalPages])

  useEffect(() => {
    if (tradesPage > tradesTotalPages) setTradesPage(tradesTotalPages)
  }, [tradesPage, tradesTotalPages])

  useEffect(() => {
    if (!logViewRef.current) return
    logViewRef.current.scrollTop = logViewRef.current.scrollHeight
  }, [activeLogTab, botLogs, backtestLogs])

  const chartLabels = useMemo(() => {
    return [...trades]
      .filter((t) => t.time)
      .sort((a, b) => new Date(a.time ?? 0).getTime() - new Date(b.time ?? 0).getTime())
      .map((t) => new Date(t.time ?? '').toLocaleTimeString())
  }, [trades])

  const cumulativePnl = useMemo(() => {
    const sorted = [...trades]
      .filter((t) => t.time)
      .sort((a, b) => new Date(a.time ?? 0).getTime() - new Date(b.time ?? 0).getTime())

    let total = 0
    return sorted.map((t) => {
      total += t.pnl ?? 0
      return total
    })
  }, [trades])

  const tradePnlBars = useMemo(() => {
    return [...trades]
      .filter((t) => t.time)
      .sort((a, b) => new Date(a.time ?? 0).getTime() - new Date(b.time ?? 0).getTime())
      .map((t) => t.pnl ?? 0)
  }, [trades])

  const lineChartData = {
    labels: chartLabels,
    datasets: [
      {
        label: 'Cumulative P&L',
        data: cumulativePnl,
        borderColor: '#0f172a',
        backgroundColor: 'rgba(15, 23, 42, 0.1)',
        tension: 0.3,
      },
    ],
  }

  const barChartData = {
    labels: chartLabels,
    datasets: [
      {
        label: 'Trade P&L',
        data: tradePnlBars,
        backgroundColor: tradePnlBars.map((p) => (p >= 0 ? '#16a34a' : '#dc2626')),
      },
    ],
  }

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1>ZeroHero Trading Dashboard</h1>
          <p className="muted">Live monitoring, positions, trades, and backtest summary</p>
        </div>
        <div className="dashboard__meta">
          <span className={`status-badge ${status?.status === 'online' ? 'online' : 'offline'}`}>
            {status?.status ?? 'offline'}
          </span>
          <span className={`status-badge ${streamStatus === 'connected' ? 'online' : 'offline'}`}>
            stream {streamStatus}
          </span>
          <button className="refresh" onClick={fetchAll}>Refresh</button>
          <span className="muted">
            {lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString()}` : 'Not updated yet'}
          </span>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      <section className="card-grid">
        <div className="card">
          <p className="card__label">Paper Trading</p>
          <h3>{status?.paper_trading ? 'Enabled' : 'Disabled'}</h3>
          <p className="muted">Bot version {status?.version ?? '—'}</p>
        </div>
        <div className="card">
          <p className="card__label">Capital</p>
          <h3>{status?.capital !== undefined ? `₹${status.capital.toLocaleString()}` : '—'}</h3>
          <p className="muted">Configured capital</p>
        </div>
        <div className={`card ${totalOpenPnl >= 0 ? 'positive' : 'negative'}`}>
          <p className="card__label">Open P&L</p>
          <h3>{totalOpenPnl >= 0 ? '₹' : '-₹'}{Math.abs(totalOpenPnl).toLocaleString()}</h3>
          <p className="muted">Live positions</p>
        </div>
        <div className="card">
          <p className="card__label">Trades (Recent)</p>
          <h3>{totalTrades}</h3>
          <p className="muted">Last 50 trades</p>
        </div>
      </section>

      <section className="grid-2">
        <div className="panel">
          <h2>Performance Metrics</h2>
          <div className="metric-grid">
            <div>
              <p className="metric__label">Total Return</p>
              <p className={`metric__value ${(totalReturn ?? 0) >= 0 ? 'positive' : 'negative'}`}>
                {formatPercent(totalReturn)}
              </p>
            </div>
            <div>
              <p className="metric__label">Win Rate</p>
              <p className="metric__value">{formatPercent(winRate)}</p>
            </div>
            <div>
              <p className="metric__label">Sharpe Ratio</p>
              <p className="metric__value">{sharpe !== undefined ? sharpe.toFixed(2) : '—'}</p>
            </div>
            <div>
              <p className="metric__label">Max Drawdown</p>
              <p className="metric__value">{formatPercent(maxDrawdown)}</p>
            </div>
          </div>
        </div>

        <div className="panel">
          <h2>Latest Backtest</h2>
          {backtest ? (
            <div className="metric-grid">
              <div>
                <p className="metric__label">File</p>
                <p className="metric__value">{backtest.file}</p>
              </div>
              <div>
                <p className="metric__label">Total Return</p>
                <p className={`metric__value ${(backtest.total_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}`}>
                  {formatPercent(backtest.total_return_pct)}
                </p>
              </div>
              <div>
                <p className="metric__label">Win Rate</p>
                <p className="metric__value">{formatPercent(backtest.win_rate_pct)}</p>
              </div>
              <div>
                <p className="metric__label">Sharpe</p>
                <p className="metric__value">{backtest.sharpe_ratio !== undefined ? backtest.sharpe_ratio.toFixed(2) : '—'}</p>
              </div>
              <div>
                <p className="metric__label">Max Drawdown</p>
                <p className="metric__value">{formatPercent(backtest.max_drawdown_pct)}</p>
              </div>
              <div>
                <p className="metric__label">Total Trades</p>
                <p className="metric__value">{backtest.total_trades ?? '—'}</p>
              </div>
              <div>
                <p className="metric__label">Profit Factor</p>
                <p className="metric__value">{backtest.profit_factor !== undefined ? backtest.profit_factor.toFixed(2) : '—'}</p>
              </div>
              <div>
                <p className="metric__label">Updated</p>
                <p className="metric__value">{new Date(backtest.updated_at).toLocaleString()}</p>
              </div>
            </div>
          ) : (
            <p className="muted">No backtest report found.</p>
          )}
        </div>
      </section>

      <section className="grid-2">
        <div className="panel">
          <h2>Live P&L Curve</h2>
          {chartLabels.length > 1 ? (
            <div className="chart">
              <Line
                data={lineChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: {
                    legend: { display: false },
                    title: { display: false },
                  },
                }}
              />
            </div>
          ) : (
            <p className="muted">Not enough trades to render chart.</p>
          )}
        </div>

        <div className="panel">
          <h2>Trade P&L Distribution</h2>
          {chartLabels.length > 1 ? (
            <div className="chart">
              <Bar
                data={barChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: {
                    legend: { display: false },
                    title: { display: false },
                  },
                }}
              />
            </div>
          ) : (
            <p className="muted">Not enough trades to render chart.</p>
          )}
        </div>
      </section>

      <section className="grid-2">
        <div className="panel">
          <h2>Controls</h2>
          <div className="control-grid">
            <div className="control-card">
              <p className="metric__label">Live Bot</p>
              <p className="metric__value">
                {control?.bot_running ? 'Running' : 'Stopped'}
              </p>
              <div className="button-row">
                <button className="action" onClick={handleStartBot} disabled={control?.bot_running}>
                  Start Bot
                </button>
                <button className="action ghost" onClick={handleStopBot} disabled={!control?.bot_running}>
                  Stop Bot
                </button>
              </div>
              {control && control.bot_exit_code !== null && !control.bot_running && (
                <p className="muted">Exit code: {control.bot_exit_code}</p>
              )}
              {control?.bot_pid && <p className="muted">PID: {control.bot_pid}</p>}
            </div>

            <div className="control-card">
              <p className="metric__label">Backtest</p>
              <p className="metric__value">
                {control?.backtest_running ? 'Running' : 'Idle'}
              </p>
              <div className="form-row">
                <label>
                  Symbol
                  <input
                    value={backtestSymbol}
                    onChange={(e) => setBacktestSymbol(e.target.value)}
                    placeholder="NSE_INDEX|Nifty 50"
                  />
                </label>
                <label>
                  Days
                  <input
                    type="number"
                    min={1}
                    value={backtestDays}
                    onChange={(e) => setBacktestDays(Number(e.target.value))}
                  />
                </label>
              </div>
              <button className="action" onClick={handleRunBacktest} disabled={control?.backtest_running}>
                Run Backtest
              </button>
              {control && control.backtest_exit_code !== null && !control.backtest_running && (
                <p className="muted">Exit code: {control.backtest_exit_code}</p>
              )}
              {control?.backtest_pid && <p className="muted">PID: {control.backtest_pid}</p>}
            </div>
          </div>
        </div>

        <div className="panel">
          <h2>Open Positions</h2>
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Entry</th>
                  <th>Current</th>
                  <th>Qty</th>
                  <th>P&L</th>
                </tr>
              </thead>
              <tbody>
                {recentPositions.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="muted">No open positions</td>
                  </tr>
                ) : (
                  recentPositions.map((p) => (
                    <tr key={`${p.symbol}-${p.time ?? 'na'}`}>
                      <td>{p.symbol}</td>
                      <td className={p.side === 'BUY' ? 'positive' : 'negative'}>{p.side}</td>
                      <td>{formatCurrency(p.entry_price)}</td>
                      <td>{formatCurrency(p.current_price)}</td>
                      <td>{p.quantity}</td>
                      <td className={p.pnl >= 0 ? 'positive' : 'negative'}>
                        {p.pnl !== null && p.pnl !== undefined
                          ? `${p.pnl >= 0 ? '₹' : '-₹'}${Math.abs(p.pnl).toFixed(2)}`
                          : '—'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <div className="pagination">
            <button
              className="page-btn"
              onClick={() => setPositionsPage((p) => Math.max(1, p - 1))}
              disabled={safePositionsPage <= 1}
            >
              Previous
            </button>
            <span className="page-info">
              Page {safePositionsPage} of {positionsTotalPages}
            </span>
            <button
              className="page-btn"
              onClick={() => setPositionsPage((p) => Math.min(positionsTotalPages, p + 1))}
              disabled={safePositionsPage >= positionsTotalPages}
            >
              Next
            </button>
          </div>
        </div>

        <div className="panel">
          <h2>Recent Trades</h2>
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Entry</th>
                  <th>Exit</th>
                  <th>P&L</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {recentTrades.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="muted">No trades yet</td>
                  </tr>
                ) : (
                  recentTrades.map((t) => (
                    <tr key={t.id}>
                      <td>{t.symbol}</td>
                      <td className={t.side === 'BUY' ? 'positive' : 'negative'}>{t.side}</td>
                      <td>{formatCurrency(t.entry)}</td>
                      <td>{formatCurrency(t.exit)}</td>
                      <td className={(t.pnl ?? 0) >= 0 ? 'positive' : 'negative'}>
                        {t.pnl !== null && t.pnl !== undefined ? `${t.pnl >= 0 ? '₹' : '-₹'}${Math.abs(t.pnl).toFixed(2)}` : '—'}
                      </td>
                      <td>{t.status}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <div className="pagination">
            <button
              className="page-btn"
              onClick={() => setTradesPage((p) => Math.max(1, p - 1))}
              disabled={safeTradesPage <= 1}
            >
              Previous
            </button>
            <span className="page-info">
              Page {safeTradesPage} of {tradesTotalPages}
            </span>
            <button
              className="page-btn"
              onClick={() => setTradesPage((p) => Math.min(tradesTotalPages, p + 1))}
              disabled={safeTradesPage >= tradesTotalPages}
            >
              Next
            </button>
          </div>
        </div>
      </section>

      <section className="grid-2">
        <div className="panel">
          <h2>Logs</h2>
          <div className="tab-row">
            <button
              className={`tab ${activeLogTab === 'bot' ? 'active' : ''}`}
              onClick={() => setActiveLogTab('bot')}
            >
              Bot Logs
            </button>
            <button
              className={`tab ${activeLogTab === 'backtest' ? 'active' : ''}`}
              onClick={() => setActiveLogTab('backtest')}
            >
              Backtest Logs
            </button>
          </div>
          <div className="log-view" ref={logViewRef}>
            {activeLogs.length === 0 ? (
              <p className="muted">No logs yet.</p>
            ) : (
              activeLogs.map((entry, idx) => (
                <div key={`${entry.time}-${idx}`} className="log-line">
                  <span className="log-time">{new Date(entry.time).toLocaleTimeString()}</span>
                  <span className={`log-stream ${entry.stream}`}>{entry.stream}</span>
                  <span className="log-message">{entry.message}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </div>
  )
}

export default App
