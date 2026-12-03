
from app.services.ai_reply import ai_reply_service


test_messages = [
    # General business
    "I am interested in your services",
    "What services does Rajan's Multi_Verse Tech offer?",

    # Real Estate
    "Ungal project price evlo?",
    "Mujhe property ke details chahiye",
    "Do you have any 2BHK apartments?",
    "Where is your real estate business located?",

    # Technology
    "Do you develop mobile apps?",
    "Can you build an AI chatbot?",
    "Ungaloda web development service irukka?",

    # Mixed language
    "Price details please sollunga",
    "Mujhe website banwana hai, can you help?"
]


for message in test_messages:
    print("\n" + "=" * 60)
    print("Customer:", message)

    try:
        reply = ai_reply_service.generate_reply(message)
        print("SocialFlow:", reply)

    except Exception as error:
        print("Error:", error)
