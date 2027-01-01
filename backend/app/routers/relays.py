import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Relay, ZoneRelayMapping
from ..schemas import ManualOverride, RelayCreate, RelayTest, RelayUpdate
from ..services.relay_service import RelayCommandError

router = APIRouter(prefix="/api/relays", tags=["relays"])


def _snapshot_relay(request: Request, relay_id: int) -> dict:
    for item in request.app.state.runtime_state.snapshot()["relays"]:
        if item["id"] == relay_id:
            return item
    raise HTTPException(404, "Relay not found")


async def _publish_relays(request: Request, db: Session) -> None:
    request.app.state.zone_service.reload(db)
    edge = request.app.state.edge_service
    edge.bump_configuration_revision()
    await edge.sync_current_config()


@router.get("")
def list_relays(request: Request) -> list[dict]:
    return request.app.state.runtime_state.snapshot()["relays"]


@router.post("", status_code=201)
async def create_relay(payload: RelayCreate, request: Request, db: Session = Depends(get_db)) -> dict:
    existing = list(db.scalars(select(Relay).order_by(Relay.id)).all())
    used_ids = {item.id for item in existing}
    slot = next((i for i in range(1, 5) if i not in used_ids), None)
    if slot is None:
        raise HTTPException(409, "The ESP32 supports at most four relay loads")
    if any(item.gpio_pin == payload.gpio_pin for item in existing):
        raise HTTPException(422, f"GPIO {payload.gpio_pin} is already assigned to another load")
    relay = Relay(id=slot, **payload.model_dump())
    db.add(relay)
    db.commit()
    await _publish_relays(request, db)
    return _snapshot_relay(request, slot)


@router.put("/{relay_id}")
async def update_relay(relay_id: int, payload: RelayUpdate, request: Request, db: Session = Depends(get_db)) -> dict:
    relay = db.get(Relay, relay_id)
    if relay is None:
        raise HTTPException(404, "Relay not found")
    collision = db.scalar(select(Relay.id).where(Relay.gpio_pin == payload.gpio_pin, Relay.id != relay_id))
    if collision is not None:
        raise HTTPException(422, f"GPIO {payload.gpio_pin} is already assigned to another load")
    for key, value in payload.model_dump().items():
        setattr(relay, key, value)
    db.commit()
    await _publish_relays(request, db)
    return _snapshot_relay(request, relay_id)


@router.delete("/{relay_id}", status_code=204)
async def delete_relay(relay_id: int, request: Request, db: Session = Depends(get_db)) -> Response:
    relay = db.get(Relay, relay_id)
    if relay is None:
        raise HTTPException(404, "Relay not found")
    total = len(db.scalars(select(Relay.id)).all())
    if total <= 1:
        raise HTTPException(409, "At least one relay load must remain configured")
    runtime_state = request.app.state.runtime_state
    is_on = runtime_state.relays.get(relay_id, relay.state)
    if is_on and request.app.state.edge_service.connected:
        await command(relay_id, False, request, db)
    runtime_state.manual_overrides.pop(relay_id, None)
    db.execute(delete(ZoneRelayMapping).where(ZoneRelayMapping.relay_id == relay_id))
    db.delete(relay)
    db.commit()
    await _publish_relays(request, db)
    return Response(status_code=204)


async def command(relay_id: int, desired: bool, request: Request, db: Session) -> dict:
    try:
        return await request.app.state.relay_service.set_state(db, relay_id, desired)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RelayCommandError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/{relay_id}/on")
async def on(relay_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    return await command(relay_id, True, request, db)


@router.post("/{relay_id}/off")
async def off(relay_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    return await command(relay_id, False, request, db)


@router.post("/{relay_id}/toggle")
async def toggle(relay_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        return await request.app.state.relay_service.toggle(db, relay_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RelayCommandError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/{relay_id}/override")
async def override(relay_id: int, payload: ManualOverride, request: Request, db: Session = Depends(get_db)) -> dict:
    occupancy = request.app.state.occupancy_service
    duration = payload.duration_seconds
    if duration is None:
        duration = occupancy.deactivation_delay if payload.state else occupancy.activation_delay
    relay_service = request.app.state.relay_service
    runtime_state = request.app.state.runtime_state
    previous_mode = runtime_state.mode
    if not runtime_state.emergency and runtime_state.mode != "manual":
        runtime_state.mode = "hybrid"
    relay_service.set_override(relay_id, payload.state, duration)
    try:
        result = await command(relay_id, payload.state, request, db)
    except Exception:
        runtime_state.manual_overrides.pop(relay_id, None)
        runtime_state.mode = previous_mode
        raise
    runtime_state.record_event(
        "override",
        f"Relay {relay_id} manually turned {'on' if payload.state else 'off'}; override expires in {duration:g}s",
        source="dashboard",
        status="temporary",
        relay_id=relay_id,
        state="on" if payload.state else "off",
        duration_seconds=duration,
    )
    return {
        **result,
        "manual_override": True,
        "override_duration_seconds": duration,
        "mode": runtime_state.mode,
    }


@router.delete("/{relay_id}/override")
async def cancel_override(relay_id: int, request: Request) -> dict:
    state = request.app.state.runtime_state
    edge = request.app.state.edge_service
    if edge.connected:
        command_id = f"override-cancel-{relay_id}-{time.time_ns()}"
        try:
            await edge.command({"type": "manual_override_cancel", "command_id": command_id, "relay_id": relay_id})
        except (ConnectionError, TimeoutError) as exc:
            raise HTTPException(503, "Override cancellation not confirmed") from exc
    state.manual_overrides.pop(relay_id, None)
    if state.mode == "hybrid" and not state.manual_overrides:
        state.mode = "automatic"
        state.record_event("mode", "Automatic control resumed", source="dashboard", status="automatic")
    return {"success": True, "mode": state.mode}


@router.post("/all-off")
async def all_off(request: Request, db: Session = Depends(get_db)) -> dict:
    results = await request.app.state.relay_service.all_off(db, "manual")
    return {"success": all(item["success"] for item in results), "results": results}


@router.post("/test")
async def test(payload: RelayTest, request: Request, db: Session = Depends(get_db)) -> dict:
    await command(payload.relay_id, True, request, db)
    try:
        await asyncio.sleep(payload.duration_seconds)
    finally:
        await command(payload.relay_id, False, request, db)
    return {"success": True, "relay_id": payload.relay_id}
