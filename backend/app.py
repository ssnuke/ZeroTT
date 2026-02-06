from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
from pydantic import BaseModel
import sys
import os
import uvicorn
from datetime import datetime
from pathlib import Path
import csv
import asyncio
import subprocess
import signal
from collections import deque
import threading

from database import DatabaseManager, PositionStatus, TradeStatus, Trade
from utils.config_loader import load_config
from utils.logger import get_logger
from analytics.performance_metrics import PerformanceMetrics

logger = get_logger(__name__)

# Initialize FastAPI
app = FastAPI(title="ZeroHero Bot Dashboard", version="2.0.0")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for dev
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize DB and Config
try:
    db = DatabaseManager()
    config = load_config()
except Exception as e:
    logger.error(f"Failed to initialize backend resources: {e}")
    # We allow startup even if resources fail, but endpoints will error
    db = None
    config = None

# Pydantic Models for Response
class BotStatus(BaseModel):
    status: str
    capital: float
    paper_trading: bool
    version: str

class PositionModel(BaseModel):
    symbol: str
    side: str
    entry_price: float
    current_price: float
    quantity: int
    pnl: float
    time: Optional[str]

class TradeModel(BaseModel):
    id: int
    symbol: str
    side: str
    entry: float
    exit: Optional[float]
    pnl: Optional[float]
    status: str
    time: Optional[str]

class BacktestSummary(BaseModel):
    file: str
    updated_at: str
    total_return_pct: Optional[float]
    sharpe_ratio: Optional[float]
    max_drawdown_pct: Optional[float]
    win_rate_pct: Optional[float]
    total_trades: Optional[int]
    profit_factor: Optional[float]

class BacktestReport(BaseModel):
    file: str
    report_type: str
    updated_at: str

class StreamSnapshot(BaseModel):
    status: Optional[BotStatus]
    positions: List[PositionModel]
    trades: List[TradeModel]
    metrics: Optional[dict]
    backtest: Optional[BacktestSummary]
    control: Optional[dict]
    bot_logs: Optional[List[dict]]
    backtest_logs: Optional[List[dict]]
    timestamp: str

class ControlStatus(BaseModel):
    bot_running: bool
    bot_pid: Optional[int]
    bot_exit_code: Optional[int]
    backtest_running: bool
    backtest_pid: Optional[int]
    backtest_exit_code: Optional[int]

@app.get("/api/status", response_model=BotStatus)
async def get_status():
    """Get general bot status."""
    if not config:
        raise HTTPException(status_code=503, detail="Configuration not loaded")
    
    return {
        "status": "online",
        "capital": config.trading.initial_capital, # Placeholder
        "paper_trading": config.trading.paper_trading,
        "version": "2.0.0"
    }

@app.get("/api/positions", response_model=List[PositionModel])
async def get_positions():
    """Get open positions."""
    if not db:
        raise HTTPException(status_code=503, detail="Database connection failed")
        
    try:
        positions = db.get_open_positions()
        return [{
            "symbol": p.symbol,
            "side": p.side.value,
            "entry_price": p.entry_price,
            "current_price": p.current_price,
            "quantity": p.quantity,
            "pnl": (p.current_price - p.entry_price) * p.quantity if p.side.value == "BUY" else (p.entry_price - p.current_price) * p.quantity,
            "time": p.opened_at.isoformat() if p.opened_at else None
        } for p in positions]
    except Exception as e:
        logger.error(f"Error fetching positions: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/trades", response_model=List[TradeModel])
async def get_trades():
    """Get recent trades."""
    if not db:
        raise HTTPException(status_code=503, detail="Database connection failed")

    try:
        with db.session() as session:
            trades = session.query(Trade).order_by(Trade.timestamp.desc()).limit(50).all()
            return [{
                "id": t.id,
                "symbol": t.symbol,
                "side": t.side.value,
                "entry": t.entry_price,
                "exit": t.exit_price,
                "pnl": t.pnl,
                "status": t.status.value,
                "time": t.timestamp.isoformat() if t.timestamp else None
            } for t in trades]
    except Exception as e:
        logger.error(f"Error fetching trades: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/metrics")
async def get_metrics():
    """Get calculated performance metrics."""
    if not db or not config:
        raise HTTPException(status_code=503, detail="Resources not ready")

    try:
        with db.session() as session:
            trades = session.query(Trade).filter(Trade.status == TradeStatus.EXECUTED).all()
            metrics = PerformanceMetrics.calculate_summary(trades, config.trading.initial_capital)
            return metrics
    except Exception as e:
        logger.error(f"Error calculating metrics: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _resolve_backtest_dir() -> Optional[Path]:
    """Find the backtest_results directory."""
    base_dir = Path(__file__).resolve().parent
    root_dir = base_dir.parent
    candidates = [
        root_dir / "backtest_results",
        base_dir / "backtest_results",
        Path("/app/backtest_results"),
    ]

    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate

    return None


def _get_latest_backtest_csv(backtest_dir: Path) -> Optional[Path]:
    """Get the most recent backtest CSV file."""
    csv_files = list(backtest_dir.glob("backtest_*.csv"))
    if not csv_files:
        return None
    return max(csv_files, key=lambda p: p.stat().st_mtime)


def _read_backtest_metrics(csv_path: Path) -> dict:
    """Read metrics row from a backtest CSV export."""
    metrics = {
        "total_return_pct": None,
        "sharpe_ratio": None,
        "max_drawdown_pct": None,
        "win_rate_pct": None,
        "total_trades": None,
        "profit_factor": None,
    }

    try:
        with open(csv_path, "r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("entry_time") == "METRICS":
                    metrics["total_return_pct"] = _safe_float(row.get("total_return_pct"))
                    metrics["sharpe_ratio"] = _safe_float(row.get("sharpe_ratio"))
                    metrics["max_drawdown_pct"] = _safe_float(row.get("max_drawdown_pct"))
                    metrics["win_rate_pct"] = _safe_float(row.get("win_rate_pct"))
                    metrics["total_trades"] = _safe_int(row.get("total_trades"))
                    metrics["profit_factor"] = _safe_float(row.get("profit_factor"))
                    break
    except Exception as e:
        logger.error(f"Failed to parse backtest metrics: {e}")

    return metrics


def _safe_float(value: Optional[str]) -> Optional[float]:
    try:
        return float(value) if value not in (None, "") else None
    except Exception:
        return None


def _safe_int(value: Optional[str]) -> Optional[int]:
    try:
        return int(float(value)) if value not in (None, "") else None
    except Exception:
        return None


def _build_positions_payload():
    positions = db.get_open_positions() if db else []
    return [
        {
            "symbol": p.symbol,
            "side": p.side.value,
            "entry_price": p.entry_price,
            "current_price": p.current_price,
            "quantity": p.quantity,
            "pnl": (p.current_price - p.entry_price) * p.quantity if p.side.value == "BUY" else (p.entry_price - p.current_price) * p.quantity,
            "time": p.opened_at.isoformat() if p.opened_at else None,
        }
        for p in positions
    ]


def _build_trades_payload(limit: int = 50):
    if not db:
        return []
    with db.session() as session:
        trades = session.query(Trade).order_by(Trade.timestamp.desc()).limit(limit).all()
        return [
            {
                "id": t.id,
                "symbol": t.symbol,
                "side": t.side.value,
                "entry": t.entry_price,
                "exit": t.exit_price,
                "pnl": t.pnl,
                "status": t.status.value,
                "time": t.timestamp.isoformat() if t.timestamp else None,
            }
            for t in trades
        ]


def _build_metrics_payload():
    if not db or not config:
        return None
    with db.session() as session:
        trades = session.query(Trade).filter(Trade.status == TradeStatus.EXECUTED).all()
        return PerformanceMetrics.calculate_summary(trades, config.trading.initial_capital)


def _build_status_payload():
    if not config:
        return None
    return {
        "status": "online",
        "capital": config.trading.initial_capital,
        "paper_trading": config.trading.paper_trading,
        "version": "2.0.0",
    }


def _build_backtest_payload() -> Optional[dict]:
    backtest_dir = _resolve_backtest_dir()
    if not backtest_dir:
        return None
    latest_csv = _get_latest_backtest_csv(backtest_dir)
    if not latest_csv:
        return None
    metrics = _read_backtest_metrics(latest_csv)
    return {
        "file": latest_csv.name,
        "updated_at": datetime.fromtimestamp(latest_csv.stat().st_mtime).isoformat(),
        **metrics,
    }


BOT_PROCESS: Optional[subprocess.Popen] = None
BACKTEST_PROCESS: Optional[subprocess.Popen] = None
LOG_BUFFERS = {
    "bot": deque(maxlen=400),
    "backtest": deque(maxlen=400),
}


def _append_log(target: str, stream: str, message: str) -> None:
    LOG_BUFFERS[target].append({
        "time": datetime.utcnow().isoformat(),
        "stream": stream,
        "message": message.rstrip("\n"),
    })


def _stream_process_output(target: str, process: subprocess.Popen) -> None:
    def _reader(pipe, stream_name: str):
        if not pipe:
            return
        for line in iter(pipe.readline, ''):
            if not line:
                break
            _append_log(target, stream_name, line)

    threading.Thread(target=_reader, args=(process.stdout, "stdout"), daemon=True).start()
    threading.Thread(target=_reader, args=(process.stderr, "stderr"), daemon=True).start()


def _get_control_status() -> dict:
    return {
        "bot_running": BOT_PROCESS is not None and BOT_PROCESS.poll() is None,
        "bot_pid": BOT_PROCESS.pid if BOT_PROCESS and BOT_PROCESS.poll() is None else None,
        "bot_exit_code": BOT_PROCESS.poll() if BOT_PROCESS else None,
        "backtest_running": BACKTEST_PROCESS is not None and BACKTEST_PROCESS.poll() is None,
        "backtest_pid": BACKTEST_PROCESS.pid if BACKTEST_PROCESS and BACKTEST_PROCESS.poll() is None else None,
        "backtest_exit_code": BACKTEST_PROCESS.poll() if BACKTEST_PROCESS else None,
    }


@app.get("/api/backtests", response_model=List[BacktestReport])
async def list_backtests():
    """List available backtest reports."""
    backtest_dir = _resolve_backtest_dir()
    if not backtest_dir:
        return []

    reports: List[BacktestReport] = []
    for file_path in sorted(backtest_dir.glob("backtest_*"), key=lambda p: p.stat().st_mtime, reverse=True):
        report_type = file_path.suffix.lstrip(".")
        reports.append({
            "file": file_path.name,
            "report_type": report_type,
            "updated_at": datetime.fromtimestamp(file_path.stat().st_mtime).isoformat(),
        })

    return reports


@app.get("/api/backtests/latest", response_model=Optional[BacktestSummary])
async def get_latest_backtest():
    """Get summary of the most recent backtest (from CSV)."""
    backtest_dir = _resolve_backtest_dir()
    if not backtest_dir:
        return None

    latest_csv = _get_latest_backtest_csv(backtest_dir)
    if not latest_csv:
        return None

    metrics = _read_backtest_metrics(latest_csv)

    return {
        "file": latest_csv.name,
        "updated_at": datetime.fromtimestamp(latest_csv.stat().st_mtime).isoformat(),
        **metrics,
    }


@app.get("/api/control/status", response_model=ControlStatus)
async def get_control_status():
    """Get current bot/backtest process status."""
    return _get_control_status()


@app.post("/api/control/bot/start", response_model=ControlStatus)
async def start_bot():
    """Start the live bot process if not running."""
    global BOT_PROCESS
    status = _get_control_status()
    if status["bot_running"]:
        return status

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    BOT_PROCESS = subprocess.Popen(
        ["python", "-u", "bot.py"],
        cwd=str(Path(__file__).resolve().parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    _append_log("bot", "system", "Bot process started")
    _stream_process_output("bot", BOT_PROCESS)

    return _get_control_status()


@app.post("/api/control/bot/stop", response_model=ControlStatus)
async def stop_bot():
    """Stop the live bot process if running."""
    global BOT_PROCESS
    if BOT_PROCESS and BOT_PROCESS.poll() is None:
        BOT_PROCESS.send_signal(signal.SIGTERM)
        _append_log("bot", "system", "Bot process stopped")
    return _get_control_status()


@app.post("/api/control/backtest/run", response_model=ControlStatus)
async def run_backtest(symbol: Optional[str] = None, days: int = 30):
    """Run a backtest in the background."""
    global BACKTEST_PROCESS
    status = _get_control_status()
    if status["backtest_running"]:
        return status

    args = ["python", "run_backtest.py"]
    if symbol:
        args.extend(["--symbol", symbol])
    if days:
        args.extend(["--days", str(days)])

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    BACKTEST_PROCESS = subprocess.Popen(
        args,
        cwd=str(Path(__file__).resolve().parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    _append_log("backtest", "system", "Backtest started")
    _stream_process_output("backtest", BACKTEST_PROCESS)

    return _get_control_status()


@app.websocket("/ws/stream")
async def stream_dashboard(websocket: WebSocket):
    """Real-time stream of dashboard data via WebSocket."""
    await websocket.accept()
    try:
        while True:
            snapshot = {
                "status": _build_status_payload(),
                "positions": _build_positions_payload(),
                "trades": _build_trades_payload(),
                "metrics": _build_metrics_payload(),
                "backtest": _build_backtest_payload(),
                "control": _get_control_status(),
                "bot_logs": list(LOG_BUFFERS["bot"]),
                "backtest_logs": list(LOG_BUFFERS["backtest"]),
                "timestamp": datetime.utcnow().isoformat(),
            }
            await websocket.send_json(snapshot)
            await asyncio.sleep(2)
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket stream error: {e}")

if __name__ == '__main__':
    uvicorn.run("app:app", host="0.0.0.0", port=5000, reload=True)
