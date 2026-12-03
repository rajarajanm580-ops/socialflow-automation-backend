
class EventStore:

    def __init__(self):
        self.processed_comments = set()

    def is_processed(self, comment_id: str) -> bool:
        return comment_id in self.processed_comments

    def mark_processed(self, comment_id: str):
        self.processed_comments.add(comment_id)


event_store = EventStore()

