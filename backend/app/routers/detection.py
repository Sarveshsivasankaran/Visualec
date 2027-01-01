from fastapi import APIRouter, HTTPException, Request

from ..schemas import DetectionSettings

router = APIRouter(prefix="/api/detection", tags=["detection"])


@router.get("/status")
def status(request: Request) -> dict:
    return request.app.state.runtime_state.snapshot()["detection"]


@router.post("/start")
def start(request: Request) -> dict:
    if request.app.state.runtime_state.emergency:
        raise HTTPException(409, "Reset the emergency stop before starting detection")
    request.app.state.detector.start()
    return {"success": True, "running": True}


@router.post("/stop")
async def stop(request: Request) -> dict:
    request.app.state.detector.stop()
    request.app.state.runtime.clear_tracking()
    return {"success": True, "running": False}


@router.put("/settings")
async def settings(payload: DetectionSettings, request: Request) -> dict:
    request.app.state.detector.configure(payload.confidence, payload.inference_interval_ms)
    request.app.state.settings.detection_confidence = payload.confidence
    request.app.state.edge_service.bump_configuration_revision()
    await request.app.state.edge_service.sync_current_config()
    return {"success": True, **payload.model_dump()}


@router.get("/latest")
def latest(request: Request) -> dict:
    state = request.app.state.runtime_state
    return {"people_count": state.detection.people_count, "detections": state.detection.detections}
