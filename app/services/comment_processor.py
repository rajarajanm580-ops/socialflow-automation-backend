
from typing import Any


class CommentProcessor:

    def __init__(self):
        self.default_keyword = "price"

    def extract_comments(self, event: dict[str, Any]) -> list[dict]:
        extracted_comments = []

        if event.get("object") != "instagram":
            return extracted_comments

        for entry in event.get("entry", []):
            account_id = entry.get("id")

            for change in entry.get("changes", []):
                if change.get("field") != "comments":
                    continue

                value = change.get("value", {})
                sender = value.get("from", {})
                media = value.get("media", {})

                comment_text = value.get("text", "")
                comment_id = value.get("id")

                if not comment_text or not comment_id:
                    continue

                extracted_comments.append({
                    "account_id": account_id,
                    "comment_id": comment_id,
                    "comment_text": comment_text,
                    "commenter_id": sender.get("id"),
                    "username": sender.get("username"),
                    "media_id": (
                        media.get("id")
                        if isinstance(media, dict)
                        else None
                    )
                })

        return extracted_comments

    def check_keyword(self, comment_text: str, keyword: str) -> bool:
        if not comment_text or not keyword:
            return False

        return keyword.strip().casefold() in comment_text.casefold()

    def process_event(
        self,
        event: dict[str, Any],
        keyword: str | None = None
    ) -> dict:

        selected_keyword = keyword or self.default_keyword
        comments = self.extract_comments(event)
        results = []

        for comment in comments:
            matched = self.check_keyword(
                comment["comment_text"],
                selected_keyword
            )

            results.append({
                **comment,
                "matched": matched,
                "matched_keyword": selected_keyword if matched else None
            })

        return {
            "status": "processed",
            "total_comments": len(comments),
            "matched_comments": sum(
                1 for item in results if item["matched"]
            ),
            "results": results
        }


comment_processor = CommentProcessor()
