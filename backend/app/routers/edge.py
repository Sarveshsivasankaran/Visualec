from fastapi import APIRouter, HTTPException, Query, Request


router = APIRouter(prefix="/api/edge", tags=["edge"])


@router.get("/status")
def status(request: Request) -> dict:
    return request.app.state.runtime_state.snapshot()["edge"]


@router.get("/measurements")
async def measurements(request: Request, after: int = Query(0, ge=0)) -> dict:
    return request.app.state.edge_service.measurements(after)


@router.post("/sync-config")
async def sync_config(request: Request) -> dict:
    edge = request.app.state.edge_service
    if not edge.ready:
        raise HTTPException(503, "Edge device is not ready")
    edge.bump_configuration_revision()
    if not await edge.sync_current_config():
        raise HTTPException(503, "Configuration delivery failed")
    return {"success": True, "configuration_revision": edge.state.edge.configuration_revision}
