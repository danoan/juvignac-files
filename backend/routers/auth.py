from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from backend.services import drive as drive_svc

router = APIRouter()


@router.get("/login")
def login():
    auth_url, _ = drive_svc.build_auth_url()
    return RedirectResponse(url=auth_url)


@router.get("/callback")
def callback(code: str, state: str):
    drive_svc.exchange_code(code, state)
    return RedirectResponse(url="/")


@router.get("/status")
def status():
    return {"authenticated": drive_svc.is_authenticated()}
