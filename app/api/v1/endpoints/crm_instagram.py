
from html import escape

import httpx
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse

from app.services.meta_oauth import meta_oauth_service
from app.services.instagram_oauth_state import (
    instagram_oauth_state_service,
)
from app.services.crm_lite_auth import crm_lite_auth_service
from app.services.meta_instagram_accounts import (
    meta_instagram_accounts_service,
)
from app.services.instagram_connection_service import (
    instagram_connection_service,
)


router = APIRouter()


def result_page(title: str, message: str, status_code: int = 200):
    return HTMLResponse(
        content=f"""
        <html>
            <body>
                <h2>{escape(title)}</h2>
                <p>{escape(message)}</p>
            </body>
        </html>
        """,
        status_code=status_code,
    )


# --------------------------------------------------
# 1. Generate CRM Lite OAuth login URL
# Called by CRM Lite backend only.
# --------------------------------------------------

@router.post("/login-url")
def crm_instagram_login_url(
    tenant_id: str = Header(alias="X-Tenant-ID"),
    timestamp: str = Header(alias="X-Timestamp"),
    signature: str = Header(alias="X-Signature"),
):

    if not crm_lite_auth_service.verify_request(
        tenant_id,
        timestamp,
        signature,
    ):
        raise HTTPException(
            status_code=401,
            detail="CRM Lite authentication failed.",
        )

    try:
        state = instagram_oauth_state_service.create_state(
            tenant_id
        )

        login_url = meta_oauth_service.get_crm_lite_login_url(
            state
        )

        return {
            "status": "success",
            "login_url": login_url,
        }

    except (ValueError, RuntimeError):
        raise HTTPException(
            status_code=500,
            detail="Could not start Instagram authorization.",
        )


# --------------------------------------------------
# 2. CRM Lite Meta OAuth callback
# --------------------------------------------------

@router.get("/callback", response_class=HTMLResponse)
async def crm_instagram_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
):

    try:
        tenant_id = (
            instagram_oauth_state_service.consume_state(
                state or ""
            )
        )

        if not tenant_id:
            return result_page(
                "Instagram connection failed",
                "Invalid, expired or already-used authorization state.",
                400,
            )

        if error:
            return result_page(
                "Authorization cancelled",
                "Instagram authorization was not completed.",
                400,
            )

        if not code:
            return result_page(
                "Authorization failed",
                "Meta did not return an authorization code.",
                400,
            )

        # Exchange the authorization code.
        token_data = (
            await meta_oauth_service.exchange_crm_lite_code(
                code
            )
        )

        access_token = token_data.get("access_token")

        if not access_token:
            return result_page(
                "Connection failed",
                "Meta did not provide an access token.",
                502,
            )

        # Discover Instagram accounts available to this token.
        accounts = (
            await meta_instagram_accounts_service.get_assigned_accounts(
                access_token
            )
        )

        if not accounts:
            return result_page(
                "No Instagram accounts found",
                "No accessible Instagram accounts were returned by Meta.",
                404,
            )

        expires_in = token_data.get("expires_in")

        try:
            expires_in = (
                int(expires_in)
                if expires_in is not None
                else None
            )
        except (ValueError, TypeError):
            expires_in = None

        raw_scopes = token_data.get("scope") or []

        if isinstance(raw_scopes, str):
            scopes = [
                item.strip()
                for item in raw_scopes.replace(",", " ").split()
                if item.strip()
            ]
        elif isinstance(raw_scopes, list):
            scopes = raw_scopes
        else:
            scopes = []

        # Save every account granted through this authorization.
        connected_accounts = []
        skipped_accounts = []

        for account in accounts:
            try:
                connection = (
                    instagram_connection_service.save_connection(
                        tenant_id=tenant_id,
                        instagram_account_id=str(
                            account["instagram_account_id"]
                        ),
                        instagram_username=account.get(
                            "instagram_username"
                        ),
                        access_token=access_token,
                        meta_user_id=(
                            str(token_data["user_id"])
                            if token_data.get("user_id")
                            else None
                        ),
                        expires_in=expires_in,
                        scopes=scopes,
                    )
                )

                connected_accounts.append(
                    connection.instagram_username
                    or connection.instagram_account_id
                )

            except ValueError:
                # Never move an Instagram account between tenants.
                skipped_accounts.append(
                    account.get("instagram_username")
                    or account.get("instagram_account_id")
                )

        if not connected_accounts:
            return result_page(
                "No accounts connected",
                "The discovered accounts could not be connected to this tenant.",
                409,
            )

        account_names = ", ".join(
            connected_accounts
        )

        message = (
            f"Successfully connected {len(connected_accounts)} "
            f"Instagram account(s): {account_names}."
        )

        if skipped_accounts:
            message += (
                f" {len(skipped_accounts)} account(s) were skipped "
                "because they are already connected to another tenant."
            )

        return result_page(
            "CRM Lite Instagram connected",
            message,
        )

    except httpx.HTTPStatusError:
        return result_page(
            "Meta API error",
            "Meta rejected the authorization or account request. "
            "Check permissions and account access.",
            502,
        )

    except httpx.RequestError:
        return result_page(
            "Connection error",
            "Could not communicate with Meta.",
            503,
        )

    except (ValueError, RuntimeError):
        return result_page(
            "Instagram connection failed",
            "The connection could not be completed. Please try again.",
            500,
        )

    except Exception:
        return result_page(
            "Instagram connection failed",
            "An unexpected error occurred. Check server logs.",
            500,
        )
