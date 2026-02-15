import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from typing import Any
from datetime import datetime, timezone

from .database import get_session, init_db, AsyncSessionLocal
from .models import Lot, Bid, LotStatus
from .schemas import LotCreate, BidCreate, LotOut
from .broadcaster import Broadcaster

EXTEND_SECONDS = 30
EXTEND_THRESHOLD = 30

broadcaster = Broadcaster()

async def auction_watcher():
    while True:
        try:
            async with AsyncSessionLocal() as session:
                q = select(Lot).where(Lot.status == LotStatus.running)
                res = await session.execute(q)
                lots = res.scalars().all()
                now = datetime.now(timezone.utc)
                for lot in lots:
                    if lot.ends_at <= now:
                        lot.status = LotStatus.ended
                        await session.commit()
                        msg = {"type": "lot_ended", "lot_id": lot.id}
                        await broadcaster.broadcast(lot.id, msg)
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(1)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    app.state: Any
    app.state.watcher_task = asyncio.create_task(auction_watcher())
    try:
        yield
    finally:
        task = getattr(app.state, 'watcher_task', None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
app = FastAPI(title='Auction Service', lifespan=lifespan)

async def _get_lock(lot_id: int):
    await broadcaster._ensure_lock(lot_id)
    return broadcaster._locks[lot_id]

@app.post('/lots', response_model=LotOut)
async def create_lot(payload: LotCreate, session: AsyncSession = Depends(get_session)):
    ends_at = datetime.now(timezone.utc) + timedelta(seconds=payload.duration_seconds)
    lot = Lot(
        title=payload.title,
        start_price=Decimal(payload.start_price),
        current_price=Decimal(payload.start_price),
        ends_at=ends_at,
        status=LotStatus.running,
    )
    session.add(lot)
    await session.commit()
    await session.refresh(lot)

    return LotOut.model_validate(lot)

@app.get('/lots')
async def list_active_lots(session: AsyncSession = Depends(get_session)):
    q = select(Lot).where(Lot.status == LotStatus.running)
    res = await session.execute(q)
    lots = res.scalars().all()

    return [LotOut.model_validate(l) for l in lots]


@app.post('/lots/{lot_id}/bids')
async def place_bid(lot_id: int, bid: BidCreate, session: AsyncSession = Depends(get_session)):
    lock = await _get_lock(lot_id)
    async with lock:
        q = select(Lot).where(Lot.id == lot_id)
        res = await session.execute(q)
        lot = res.scalar_one_or_none()
        if not lot:
            raise HTTPException(status_code=404, detail='Lot not found')
        if lot.status != LotStatus.running:
            raise HTTPException(status_code=400, detail='Lot is not running')

        now = datetime.now(timezone.utc)
        if lot.ends_at <= now:
            lot.status = LotStatus.ended
            await session.commit()
            await broadcaster.broadcast(lot.id, {"type": "lot_ended", "lot_id": lot.id})
            raise HTTPException(status_code=400, detail='Lot is not running')

        amount = Decimal(bid.amount)
        if amount <= lot.current_price:
            raise HTTPException(status_code=400, detail='Bid must be greater than current price')

        db_bid = Bid(lot_id=lot.id, bidder=bid.bidder, amount=amount)
        session.add(db_bid)

        lot.current_price = amount
        lot.current_bidder = bid.bidder

        now = datetime.now(timezone.utc)
        remaining = (lot.ends_at - now).total_seconds()
        time_extended = False
        if remaining < EXTEND_THRESHOLD:
            lot.ends_at = now + timedelta(seconds=EXTEND_SECONDS)
            time_extended = True

        await session.commit()
        await session.refresh(lot)

    message = {
        'type': 'bid_placed',
        'lot_id': lot.id,
        'bidder': bid.bidder,
        'amount': float(amount),
    }

    await broadcaster.broadcast(lot.id, message)

    if time_extended:
        ext_msg = {
            'type': 'time_extended',
            'lot_id': lot.id,
            'new_ends_at': lot.ends_at.isoformat(),
        }

        await broadcaster.broadcast(lot.id, ext_msg)

    return JSONResponse(status_code=201, content={'detail': 'Bid placed'})

@app.websocket('/ws/lots/{lot_id}')
async def ws_lot_endpoint(websocket: WebSocket, lot_id: int):
    await websocket.accept()
    await broadcaster.register(lot_id, websocket)
    try:
        while True:
            try:
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
    finally:
            await broadcaster.unregister(lot_id, websocket)