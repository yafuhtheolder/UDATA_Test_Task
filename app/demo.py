import asyncio
import json
import requests
import websockets
import time
import threading

BASE_URL = "http://localhost:8000"

def create_lot(title="Demo lot", start_price=100, duration_seconds=10):
    print("\n--- Creating lot ---")
    r = requests.post(
        f"{BASE_URL}/lots",
        json={"title": title, "start_price": start_price, "duration_seconds": duration_seconds},
        timeout=10,
    )
    print("Create response:", r.status_code, r.text)
    r.raise_for_status()

    return r.json()


async def ws_listener(lot_id: int, stop_event: asyncio.Event):
    uri = f"ws://localhost:8000/ws/lots/{lot_id}"
    print(f"\n--- WS: connecting to {uri} ---")
    try:
        async with websockets.connect(uri) as ws:
            print("--- WS connected ---")
            while not stop_event.is_set():
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    print("WS EVENT:", msg)
                except asyncio.TimeoutError:
                    continue
    except Exception as e:
        print("WS error:", e)
    finally:
        print("--- WS listener finished ---")


def place_bid(lot_id: int, bidder: str, amount: float):
    print(f"\nPlacing bid: lot={lot_id}, bidder={bidder}, amount={amount}")
    r = requests.post(
        f"{BASE_URL}/lots/{lot_id}/bids",
        json={"bidder": bidder, "amount": amount},
        timeout=10,
    )
    print("Response:", r.status_code, r.text)
    return r


def main():
    lot = create_lot(title="Demo lot (short)", start_price=100, duration_seconds=3)
    lot_id = lot["id"]
    print("Lot ID:", lot_id)
    print("Lot data:", json.dumps(lot, indent=2))

    stop_event = asyncio.Event()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    ws_task = loop.create_task(ws_listener(lot_id, stop_event))
    threading.Thread(target=loop.run_forever, daemon=True).start()

    time.sleep(1.0)

    placed_bid_200 = place_bid(lot_id, "Alice", 120.0)
    if placed_bid_200.status_code == 201:
        print("Valid bid accepted - success")
    else:
        print("Unexpected response for valid bid - failure")

    time.sleep(0.5)

    placed_bid_400 = place_bid(lot_id, "Bob", 110.0)
    if placed_bid_400.status_code == 400:
        print("Low bid correctly rejected - success")
    else:
        print("Low bid response unexpected - failure")

    time.sleep(0.5)

    fake_lot_id = 999999
    placed_bid_404 = place_bid(fake_lot_id, "Eve", 200.0)
    if placed_bid_404.status_code == 404:
        print("Bid on nonexistent lot returned 404 - success")
    else:
        print("Bid on nonexistent lot: unexpected response - failure")

    print("\n--- Waiting for lot to end ---")
    time.sleep(30)

    print("\n--- Trying to place bid after lot ended ---")
    r = place_bid(lot_id, "Charlie", 300.0)
    if r.status_code == 400:
        print("Bid after end correctly rejected (lot not running) - success")
    else:
        print("Bid after end: unexpected response", r.status_code, r.text)

    print("\nStopping websocket listener...")
    loop.call_soon_threadsafe(stop_event.set)
    try:
        loop.call_soon_threadsafe(stop_event.set)
        time.sleep(1)
        loop.call_soon_threadsafe(loop.stop)
    except Exception:
        pass

    print("\n--- Demo finished ---")


if __name__ == "__main__":
    main()
