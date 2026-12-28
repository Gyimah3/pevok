"""The company's logo. Its address holds a fingerprint of the picture, so it cannot be guessed."""

from fastapi import APIRouter, HTTPException, Request, Response

from pevok.core.picture import LARGEST, NotAPicture, check_png
from pevok.db.engine import Sessions
from pevok.interviews.company import logo_picture

FOREVER = "public, max-age=31536000, immutable"


def address(fingerprint: str | None) -> str | None:
    return fingerprint and f"/logo/{fingerprint}"


async def sent_picture(request: Request) -> bytes:
    """Stops reading once it is too big, whatever the sender says its size is."""
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > LARGEST:
            break
    try:
        check_png(data)
    except NotAPicture:
        raise HTTPException(422, "not_a_picture") from None
    return data


def logo_routes(sessions: Sessions) -> APIRouter:
    routes = APIRouter()

    @routes.get("/logo/{fingerprint}")
    async def show(fingerprint: str) -> Response:
        async with sessions() as db:
            picture = await logo_picture(db, fingerprint)
        if picture is None:
            raise HTTPException(404, "not_found")
        return Response(picture, media_type="image/png", headers={"Cache-Control": FOREVER})

    return routes
