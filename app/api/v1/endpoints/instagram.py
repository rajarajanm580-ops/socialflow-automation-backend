import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from app.services.instagram import instagram_service
from app.services.meta_oauth import meta_oauth_service
from app.services.token_store import token_store


router = APIRouter()


# --------------------------------------------------
# 1. Instagram Integration Status
# --------------------------------------------------

@router.get("/status")
def instagram_status():

    configured = token_store.is_configured()

    return {
        "service": "Instagram",
        "status": (
            "configured"
            if configured
            else "waiting_for_meta_setup"
        ),
        "message": (
            "Instagram credentials are stored"
            if configured
            else "Instagram integration service is ready"
        )
    }
# --------------------------------------------------
# 2. Get Connected Instagram Accounts
# --------------------------------------------------

@router.get("/accounts")
async def get_instagram_accounts():

    try:
        accounts = await instagram_service.get_assigned_instagram_accounts()

        return {
            "service": "Instagram",
            "status": "success",
            "count": len(accounts),
            "accounts": accounts
        }

    except httpx.HTTPStatusError:
        raise HTTPException(
            status_code=502,
            detail=(
                "Meta rejected the account request. "
                "Check token validity and permissions."
            )
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Could not connect to Meta API."
        )

    except RuntimeError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

# --------------------------------------------------
# 2. Check Comment Keywords
# --------------------------------------------------

@router.post("/check-keyword")
def check_keyword(
    comment_text: str,
    keyword: str
):

    matched = instagram_service.contains_keyword(
        comment_text,
        keyword
    )

    return {
        "comment": comment_text,
        "keyword": keyword,
        "matched": matched
    }


# --------------------------------------------------
# 3. Start Meta Login
# --------------------------------------------------

@router.get("/login")
def instagram_login():

    try:
        state = meta_oauth_service.generate_state()
        login_url = meta_oauth_service.get_login_url(state)

        return RedirectResponse(
            url=login_url,
            status_code=302
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc)
        )


# --------------------------------------------------
# 4. Meta Login Callback
# --------------------------------------------------

@router.get("/callback", response_class=HTMLResponse)
async def instagram_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None
):

    if not meta_oauth_service.validate_state(state or ""):
        return HTMLResponse(
            content="<h2>Invalid or expired login state. Please try again.</h2>",
            status_code=400
        )

    if error:
        return HTMLResponse(
            content="<h2>Meta authorization was not completed.</h2>",
            status_code=400
        )

    if not code:
        return HTMLResponse(
            content="<h2>Authorization code was not received.</h2>",
            status_code=400
        )

    try:
        token_data = await meta_oauth_service.exchange_code(code)

        return HTMLResponse(
            content="""
            <html>
                <body>
                    <h2>SocialFlow Automation</h2>
                    <p>Meta authorization completed.</p>
                    <p>Token storage integration is pending.</p>
                </body>
            </html>
            """
        )

    except Exception:
        return HTMLResponse(
            content="<h2>Meta token exchange failed. Please check server logs.</h2>",
            status_code=502
        )
