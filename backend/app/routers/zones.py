from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Relay, Zone, ZoneRelayMapping
from ..schemas import ZoneCreate, ZoneLayoutItem, ZoneUpdate

router = APIRouter(prefix="/api/zones", tags=["zones"])


def query_zones(db: Session) -> list[Zone]:
    return list(db.scalars(select(Zone).options(selectinload(Zone.mappings)).order_by(Zone.id)).all())


@router.get("")
def list_zones(db: Session = Depends(get_db)) -> list[dict]:
    from ..services.zone_service import ZoneService
    return [ZoneService.serialize(zone) for zone in query_zones(db)]


def validate_relays(db: Session, payload: ZoneCreate) -> None:
    if set(payload.relay_ids).difference(db.scalars(select(Relay.id))):
        raise HTTPException(422, "Zone refers to an unconfigured relay")


@router.post("", status_code=201)
async def create(payload: ZoneCreate, request: Request, db: Session = Depends(get_db)) -> dict:
    validate_relays(db, payload)
    used = set(db.scalars(select(Zone.id)))
    slot = next((i for i in range(1, 9) if i not in used), None)
    if slot is None:
        raise HTTPException(409, "The ESP32 supports at most eight zones")
    zone = Zone(id=slot, **payload.model_dump(exclude={"relay_ids", "auto_control_enabled"}, mode="json"))
    db.add(zone)
    db.flush()
    for relay_id in payload.relay_ids:
        db.add(ZoneRelayMapping(zone_id=zone.id, relay_id=relay_id, auto_control_enabled=payload.auto_control_enabled))
    db.commit()
    await publish_layout(request, db)
    return {"id": zone.id, **payload.model_dump(mode="json")}


def apply_zone(zone: Zone, payload: ZoneUpdate) -> None:
    for key, value in payload.model_dump(exclude={"id", "relay_ids", "auto_control_enabled"}, mode="json").items():
        setattr(zone, key, value)
    zone.mappings = [
        ZoneRelayMapping(relay_id=relay_id, auto_control_enabled=payload.auto_control_enabled)
        for relay_id in payload.relay_ids
    ]


async def publish_layout(request: Request, db: Session) -> None:
    request.app.state.zone_service.reload(db)
    edge = request.app.state.edge_service
    edge.bump_configuration_revision()
    await edge.sync_current_config()


@router.put("")
async def update_layout(payload: list[ZoneLayoutItem], request: Request, db: Session = Depends(get_db)) -> list[dict]:
    zones = {z.id: z for z in query_zones(db)}
    if len(payload) != len(zones) or {item.id for item in payload} != zones.keys():
        raise HTTPException(409, "Zone IDs changed or were repeated. Reload the layout before saving.")
    available = set(db.scalars(select(Relay.id)))
    if any(set(item.relay_ids) - available for item in payload):
        raise HTTPException(422, "Zone refers to an unconfigured relay")
    for item in payload:
        apply_zone(zones[item.id], item)
    db.commit()
    await publish_layout(request, db)
    return list_zones(db)


@router.put("/{zone_id}")
async def update(zone_id: int, payload: ZoneUpdate, request: Request, db: Session = Depends(get_db)) -> dict:
    zone = db.get(Zone, zone_id)
    if zone is None:
        raise HTTPException(404, "Zone not found")
    validate_relays(db, payload)
    apply_zone(zone, payload)
    db.commit()
    await publish_layout(request, db)
    return {"id": zone_id, **payload.model_dump(mode="json")}


@router.delete("/{zone_id}", status_code=204)
async def remove(zone_id: int, request: Request, db: Session = Depends(get_db)) -> Response:
    zone = db.get(Zone, zone_id)
    if zone is None:
        raise HTTPException(404, "Zone not found")
    db.delete(zone)
    db.commit()
    await publish_layout(request, db)
    return Response(status_code=204)


@router.post("/reset-default")
async def reset(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    db.execute(delete(ZoneRelayMapping))
    db.execute(delete(Zone))
    request.app.state.zone_service.seed_defaults(db)
    await publish_layout(request, db)
    return list_zones(db)
