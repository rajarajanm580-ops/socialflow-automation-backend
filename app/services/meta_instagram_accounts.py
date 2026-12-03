
import httpx

from app.core.config import settings


class MetaInstagramAccountsService:
    """Retrieves Instagram accounts assigned to a Meta user."""

    PAGE_SIZE = 100

    def _graph_url(self, path: str) -> str:
        version = settings.META_GRAPH_API_VERSION

        if not version:
            raise RuntimeError("Meta Graph API version is not configured.")

        return f"https://graph.facebook.com/{version}/{path}"

    async def get_assigned_accounts(self, access_token: str) -> list[dict]:
        if not access_token:
            raise ValueError("Meta access token is required.")

        async with httpx.AsyncClient(timeout=30.0) as client:

            # Step 1: Retrieve the authorized Meta user's ID.
            user_response = await client.get(
                self._graph_url("me"),
                params={
                    "fields": "id",
                    "access_token": access_token,
                },
            )
            user_response.raise_for_status()

            user_data = user_response.json()
            user_id = user_data.get("id")

            if not user_id:
                raise RuntimeError("Meta did not return the authorized user ID.")

            # Step 2: Retrieve Instagram accounts assigned to that user.
            url = self._graph_url(
                f"{user_id}/assigned_instagram_accounts"
            )

            params = {
                "access_token": access_token,
                "limit": self.PAGE_SIZE,
            }

            account_ids = []
            seen_cursors = set()

            while True:
                response = await client.get(url, params=params)
                response.raise_for_status()

                result = response.json()
                data = result.get("data", [])

                if not isinstance(data, list):
                    raise RuntimeError(
                        "Meta returned an unexpected accounts response."
                    )

                for account in data:
                    account_id = account.get("id")

                    if account_id and str(account_id) not in account_ids:
                        account_ids.append(str(account_id))

                paging = result.get("paging") or {}
                next_cursor = (paging.get("cursors") or {}).get("after")

                if not paging.get("next") or not next_cursor:
                    break

                if next_cursor in seen_cursors:
                    break

                seen_cursors.add(next_cursor)
                params["after"] = next_cursor

            # Step 3: Retrieve each Instagram account's username.
            accounts = []

            for account_id in account_ids:
                account_response = await client.get(
                    self._graph_url(account_id),
                    params={
                        "fields": "id,username",
                        "access_token": access_token,
                    },
                )
                account_response.raise_for_status()

                account_data = account_response.json()

                accounts.append({
                    "instagram_account_id": account_id,
                    "instagram_username": account_data.get("username"),
                })

            return accounts


meta_instagram_accounts_service = MetaInstagramAccountsService()
