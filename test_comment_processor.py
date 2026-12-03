
from app.services.comment_processor import comment_processor


# Sample Instagram webhook event
sample_event = {
    "object": "instagram",
    "entry": [
        {
            "id": "17841454016957707",
            "changes": [
                {
                    "field": "comments",
                    "value": {
                        "id": "123456789",
                        "text": "Hi, I am interested in the price details",
                        "media": {
                            "id": "987654321"
                        },
                        "from": {
                            "username": "test_customer"
                        }
                    }
                }
            ]
        }
    ]
}


# Process the event
result = comment_processor.process_event(
    sample_event,
    keyword="price"
)


print("\n--- INSTAGRAM COMMENT PROCESSOR TEST ---")
print(result)
