from fastapi import Query
from fastapi.responses import PlainTextResponse
import json
import textwrap
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request, HTTPException
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.security import verify_meta_signature

from app.services.comment_processor import comment_processor
from app.services.private_reply import private_reply_service
from app.services.instagram import instagram_service
from app.services.event_store import event_store
from app.services.dm_processor import dm_processor
from app.services.ai_reply import ai_reply_service
from app.services.conversation_memory import conversation_memory
from app.services.conversation_flow import (
    conversation_flow as conversation_flow_service
)
from app.services.lead_capture import lead_capture
from app.services.lead_repository import lead_repository
from app.services.database_knowledge import database_knowledge
from app.services.property_requirements import property_requirements_mapper
from app.services.real_estate_service import real_estate_service
from app.services.site_visit_service import site_visit_service


router = APIRouter()

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

DM_AUTO_REPLY_ENABLED = True

GALLERY_BATCH_SIZE = 2

STATE_WELCOME = "awaiting_business_type"
STATE_REAL_ESTATE = "awaiting_real_estate_category"
STATE_REQUIREMENTS = "collecting_requirements"
STATE_COMPLETED = "requirements_completed"
STATE_SITE_VISIT_DATE = "awaiting_site_visit_date"
STATE_SITE_VISIT_SLOT = "awaiting_site_visit_slot"
STATE_SITE_VISIT_DATETIME = "awaiting_site_visit_datetime"

GREETING_WORDS = {
    "hi", "hello", "hey", "start",
    "good morning", "good afternoon", "good evening"
}

SUPPORTED_DISTRICTS = (
    "Salem",
    "Namakkal",
    "Coimbatore",
    "Trichy",
)

WELCOME_MESSAGE = (
    "👋 Welcome to Rajan's Real Estate Services!\n\n"
    "Looking for your dream property? 🏡\n\n"
    "We can help you explore:\n"
    "• Residential Plots\n"
    "• Apartments\n"
    "• Villas\n"
    "• Individual Houses\n"
    "• Commercial Properties\n\n"
    "👇 To explore all our real estate services and find "
    "properties matching your requirements, "
    "please tap the REAL ESTATE button below.\n\n"
    "We're happy to help you find the right property! 😊"
)

WELCOME_BUTTONS = [
    {"title": "Real Estate", "payload": "SELECT_REAL_ESTATE"}
]

REAL_ESTATE_CATEGORIES = [
    ("Residential Plots", "REAL_ESTATE_RESIDENTIAL_PLOTS"),
    ("Apartments", "REAL_ESTATE_APARTMENTS"),
    ("Villas", "REAL_ESTATE_VILLAS"),
    ("Individual Houses", "REAL_ESTATE_INDIVIDUAL_HOUSES"),
    ("Commercial Props", "REAL_ESTATE_COMMERCIAL")
]

SERVICE_IDS = {
    "REAL_ESTATE_RESIDENTIAL_PLOTS": 1,
    "REAL_ESTATE_APARTMENTS": 2,
    "REAL_ESTATE_VILLAS": 3,
    "REAL_ESTATE_INDIVIDUAL_HOUSES": 4,
    "REAL_ESTATE_COMMERCIAL": 5
}

PROPERTY_SERVICE_IDS = set(SERVICE_IDS.values())
STATE_NATURAL_PROPERTY_ENQUIRY = "collecting_natural_property_enquiry"

PROPERTY_TYPE_SERVICE_IDS = {
    "RESIDENTIAL_PLOT": 1,
    "APARTMENT": 2,
    "VILLA": 3,
    "INDIVIDUAL_HOUSE": 4,
    "COMMERCIAL_PROPERTY": 5,
}


# --------------------------------------------------
# GENERAL HELPERS
# --------------------------------------------------

def is_allowed_dm_recipient(customer_id: str) -> bool:
    return (
        bool(customer_id)
        and str(customer_id) != str(settings.INSTAGRAM_ACCOUNT_ID)
    )


def make_one_line_reply(message):
    return " ".join(str(message).split()).strip()


def short_title(value: str) -> str:
    value = str(value).strip()
    return value if len(value) <= 20 else value[:19].rstrip() + "…"


def get_property_value(property_obj, *keys):
    for key in keys:
        if isinstance(property_obj, dict):
            value = property_obj.get(key)
        else:
            value = getattr(property_obj, key, None)

        if value is not None:
            return value

    return None


def get_property_identity(property_obj):
    property_id = get_property_value(
        property_obj, "id", "property_id"
    )

    property_name = get_property_value(
        property_obj, "name", "property_name", "title", "unit_name"
    )

    if property_id is None or not property_name:
        return None

    return {
        "id": str(property_id),
        "name": str(property_name)
    }



def append_property_broker_details(message, booking):
    """Append assigned broker and property details when available."""

    details = []

    if booking.get("broker_name"):
        details.append(
            f"Site location: {booking['broker_location']}"
        )

    if booking.get("broker_phone"):
        details.append(
            f"Broker phone: {booking['broker_phone']}"
        )

    if booking.get("broker_location"):
        details.append(
            f"Site location: {booking['broker_location']}"
        )

    if booking.get("property_address"):
        details.append(
            f"Property address: {booking['property_address']}"
        )

    if booking.get("map_location_url"):
        details.append(
            f"Google Maps: {booking['map_location_url']}"
        )

    if not details:
        return message

    return (
        message
        + "\n\nSite-visit contact details:\n"
        + "\n".join(details)
    )


def parse_site_visit_date(value):
    """Parse a customer-provided site-visit date in India Standard Time."""
    value = str(value or "").strip()
    accepted_formats = ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d")

    parsed = None
    for date_format in accepted_formats:
        try:
            parsed = datetime.strptime(value, date_format).date()
            break
        except ValueError:
            continue

    if parsed is None:
        raise ValueError(
            "Please enter the date in DD-MM-YYYY format. Example: 28-11-2026"
        )

    india_timezone = ZoneInfo("Asia/Kolkata")
    if parsed < datetime.now(india_timezone).date():
        raise ValueError("Please choose today or a future date.")

    return parsed


def parse_site_visit_datetime(value):
    """
    Parse a customer-provided site-visit date/time in India Standard Time.

    Accepted formats:
    - DD-MM-YYYY HH:MM
    - DD/MM/YYYY HH:MM
    - YYYY-MM-DD HH:MM
    - YYYY-MM-DDTHH:MM
    - DD-MM-YYYY HH:MM AM/PM
    """
    value = str(value or "").strip()

    accepted_formats = (
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M",
        "%d-%m-%Y %I:%M %p",
        "%d/%m/%Y %I:%M %p",
    )

    parsed = None

    for date_format in accepted_formats:
        try:
            parsed = datetime.strptime(value, date_format)
            break
        except ValueError:
            continue

    if parsed is None:
        raise ValueError(
            "Please enter the date and time in DD-MM-YYYY HH:MM format."
        )

    india_timezone = ZoneInfo("Asia/Kolkata")
    parsed = parsed.replace(tzinfo=india_timezone)

    if parsed <= datetime.now(india_timezone):
        raise ValueError("Please choose a future date and time.")

    return parsed


def normalize_question_options(question):
    """
    Convert database question options into a consistent list.

    Supports PostgreSQL JSON arrays, JSON strings and dictionaries.
    """

    raw_options = question.get("options") or []

    if isinstance(raw_options, str):
        try:
            raw_options = json.loads(raw_options)
        except (json.JSONDecodeError, TypeError):
            raw_options = []

    if isinstance(raw_options, dict):
        raw_options = list(raw_options.values())

    if not isinstance(raw_options, list):
        return []

    options = []

    for option in raw_options:
        if option is None:
            continue

        value = str(option).strip()

        if value:
            options.append(value)

    return list(dict.fromkeys(options))


def build_property_buttons(properties, start_index=0):
    remaining = len(properties) - start_index

    if remaining <= 0:
        return [], start_index

    display_count = 2 if remaining > 3 else min(3, remaining)

    page_properties = properties[
        start_index:start_index + display_count
    ]

    buttons = []

    for property_obj in page_properties:
        identity = get_property_identity(property_obj)

        if not identity:
            continue

        buttons.append({
            "title": short_title(identity["name"]),
            "payload": f"SFPROP|SELECT|{identity['id']}"
        })

    next_index = start_index + display_count

    if next_index < len(properties):
        buttons.append({
            "title": "More options",
            "payload": "SFPROP|MORE"
        })

    return buttons, next_index


def build_property_page_message(properties):
    return (
        "Here are properties matching your requirements:\n\n"
        + real_estate_service.format_property_message(properties)
        + "\n\nThese are fictional demo listings and prices, "
        "not actual property offers."
        + "\n\nPlease select a property below to continue."
    )


def split_instagram_text(message, max_length=900):
    message = str(message).strip()

    if not message:
        return []

    paragraphs = message.splitlines()
    chunks = []
    current = ""

    for paragraph in paragraphs:
        paragraph = paragraph.strip()

        if not paragraph:
            if current and len(current) < max_length:
                current += "\n\n"
            continue

        wrapped_lines = textwrap.wrap(
            paragraph,
            width=max_length,
            break_long_words=True,
            break_on_hyphens=False
        )

        for line in wrapped_lines:
            candidate = (
                current + "\n" + line
                if current else line
            )

            if len(candidate) <= max_length:
                current = candidate
            else:
                if current.strip():
                    chunks.append(current.strip())
                current = line

    if current.strip():
        chunks.append(current.strip())

    return chunks


# --------------------------------------------------
# EXTRACT BUTTON CLICKS AND QUICK REPLIES
# --------------------------------------------------

def extract_postbacks(data):
    results = []

    for entry in data.get("entry", []):
        for event in entry.get("messaging", []):
            sender_id = event.get("sender", {}).get("id")
            recipient_id = event.get("recipient", {}).get("id")
            postback = event.get("postback")

            if postback:
                results.append({
                    "sender_id": sender_id,
                    "recipient_id": recipient_id,
                    "payload": postback.get("payload"),
                    "title": postback.get("title"),
                    "message_id": None,
                    "event_type": "postback",
                    "timestamp": event.get("timestamp")
                })
                continue

            message = event.get("message", {})
            quick_reply = message.get("quick_reply")

            if quick_reply:
                results.append({
                    "sender_id": sender_id,
                    "recipient_id": recipient_id,
                    "payload": quick_reply.get("payload"),
                    "title": message.get("text"),
                    "message_id": message.get("mid"),
                    "event_type": "quick_reply",
                    "timestamp": event.get("timestamp")
                })

    return results


def get_category_name(payload):
    for title, category_payload in REAL_ESTATE_CATEGORIES:
        if payload == category_payload:
            return title

    return None


# --------------------------------------------------
# SAFE DELIVERY HELPERS
# --------------------------------------------------

async def deliver_text_dm(customer_id, message, planned_actions):
    if DM_AUTO_REPLY_ENABLED and is_allowed_dm_recipient(customer_id):
        await instagram_service.send_direct_message(
            recipient_id=customer_id,
            message=message
        )
        return "sent"

    planned_actions.append({
        "action": "send_direct_message",
        "message": message,
        "delivery_status": "test_mode_not_sent"
    })

    return (
        "blocked_invalid_recipient"
        if DM_AUTO_REPLY_ENABLED
        else "test_mode_not_sent"
    )


async def deliver_long_text_dm(customer_id, message, planned_actions):
    chunks = split_instagram_text(message)

    if not chunks:
        return "empty_message"

    for index, chunk in enumerate(chunks, start=1):
        status = await deliver_text_dm(
            customer_id,
            chunk,
            planned_actions
        )

        if status != "sent":
            return status

        planned_actions.append({
            "action": "long_text_chunk",
            "chunk": index,
            "total_chunks": len(chunks),
            "character_count": len(chunk),
            "delivery_status": status
        })

    return "sent"


async def deliver_button_menu(
    customer_id, message, buttons, planned_actions
):
    if DM_AUTO_REPLY_ENABLED and is_allowed_dm_recipient(customer_id):
        await instagram_service.send_button_template(
            recipient_id=customer_id,
            message=message,
            buttons=buttons
        )
        return "sent"

    planned_actions.append({
        "action": "send_button_template",
        "message": message,
        "buttons": buttons,
        "delivery_status": "test_mode_not_sent"
    })

    return (
        "blocked_invalid_recipient"
        if DM_AUTO_REPLY_ENABLED
        else "test_mode_not_sent"
    )


async def deliver_quick_reply_menu(
    customer_id, message, quick_replies, planned_actions
):
    if not quick_replies:
        return await deliver_text_dm(
            customer_id, message, planned_actions
        )

    if DM_AUTO_REPLY_ENABLED and is_allowed_dm_recipient(customer_id):
        await instagram_service.send_quick_replies(
            recipient_id=customer_id,
            message=message,
            quick_replies=quick_replies
        )
        return "sent"

    planned_actions.append({
        "action": "send_quick_replies",
        "message": message,
        "quick_replies": quick_replies,
        "delivery_status": "test_mode_not_sent"
    })

    return (
        "blocked_invalid_recipient"
        if DM_AUTO_REPLY_ENABLED
        else "test_mode_not_sent"
    )


# --------------------------------------------------
# PROPERTY GALLERY - DATABASE PHOTO URLS
# --------------------------------------------------

async def deliver_property_gallery(
    customer_id, context, planned_actions, start_index=0
):
    selected_property = context.get("selected_property") or {}

    property_name = selected_property.get(
        "name", "your selected property"
    )

    raw_photo_urls = selected_property.get("photo_urls") or []

    if isinstance(raw_photo_urls, str):
        raw_photo_urls = [raw_photo_urls]

    photo_urls = [
        url.strip()
        for url in raw_photo_urls
        if isinstance(url, str)
        and url.strip().startswith("https://")
    ]

    if not photo_urls:
        return await deliver_quick_reply_menu(
            customer_id,
            (
                f"No demo photos are attached to {property_name} yet. "
                "You can still request a quotation or see other options."
            ),
            [
                {"title": "Request quote", "payload": "SFPROP|QUOTE"},
                {"title": "See options", "payload": "SFPROP|MORE"}
            ],
            planned_actions
        )

    if start_index >= len(photo_urls):
        return await deliver_quick_reply_menu(
            customer_id,
            "There are no more demo photos in this gallery. "
            "What would you like to do next?",
            [
                {"title": "Request quote", "payload": "SFPROP|QUOTE"},
                {"title": "See options", "payload": "SFPROP|MORE"}
            ],
            planned_actions
        )

    batch = photo_urls[
        start_index:start_index + GALLERY_BATCH_SIZE
    ]

    disclaimer = (
        f"Here are illustrative demo images for {property_name}. "
        "These are sample images only, NOT actual photographs of this "
        "property or project. Actual photos, specifications, price and "
        "availability must be confirmed by our team."
    )

    disclaimer_status = await deliver_text_dm(
        customer_id,
        disclaimer,
        planned_actions
    )

    if disclaimer_status != "sent":
        return disclaimer_status

    for image_url in batch:
        if DM_AUTO_REPLY_ENABLED and is_allowed_dm_recipient(customer_id):
            response = await instagram_service.send_image(
                recipient_id=customer_id,
                image_url=image_url
            )

            planned_actions.append({
                "action": "send_gallery_image",
                "image_url": image_url,
                "delivery_status": "sent",
                "response": response
            })
        else:
            planned_actions.append({
                "action": "send_gallery_image",
                "image_url": image_url,
                "delivery_status": "test_mode_not_sent"
            })

    next_index = start_index + len(batch)

    context["gallery_index"] = next_index

    await run_in_threadpool(
        conversation_flow_service.set_context,
        customer_id,
        context,
        STATE_COMPLETED
    )

    replies = []

    if next_index < len(photo_urls):
        replies.append({
            "title": "View more photos",
            "payload": "SFPROP|MORE_PHOTOS"
        })

    replies.extend([
        {"title": "Request quote", "payload": "SFPROP|QUOTE"},
        {"title": "See options", "payload": "SFPROP|MORE"}
    ])

    return await deliver_quick_reply_menu(
        customer_id,
        "What would you like to do next?",
        replies,
        planned_actions
    )


# --------------------------------------------------
# CATEGORY MENUS
# --------------------------------------------------

async def deliver_category_menus(
    customer_id, heading, categories, planned_actions
):
    first_buttons = [
        {"title": title, "payload": payload}
        for title, payload in categories[:3]
    ]

    second_buttons = [
        {"title": title, "payload": payload}
        for title, payload in categories[3:]
    ]

    first_status = await deliver_button_menu(
        customer_id, heading, first_buttons, planned_actions
    )

    if first_status != "sent":
        return first_status

    if second_buttons:
        second_status = await deliver_button_menu(
            customer_id,
            "More services:",
            second_buttons,
            planned_actions
        )

        if second_status != "sent":
            return "partial_or_failed"

    return "sent"


async def resend_current_menu(
    customer_id, current_state, planned_actions
):
    if current_state == STATE_REAL_ESTATE:
        return await deliver_category_menus(
            customer_id,
            "🏡 Choose your real estate service:",
            REAL_ESTATE_CATEGORIES,
            planned_actions
        )

    return await deliver_button_menu(
        customer_id,
        WELCOME_MESSAGE,
        WELCOME_BUTTONS,
        planned_actions
    )


# --------------------------------------------------
# PROPERTY RESULT DELIVERY
# --------------------------------------------------

async def deliver_property_page(
    customer_id,
    properties,
    context,
    planned_actions,
    start_index=0
):
    if not properties:
        return await deliver_text_dm(
            customer_id,
            "No matching demo properties were found.",
            planned_actions
        )

    matched_properties = []

    for property_obj in properties:
        identity = get_property_identity(property_obj)

        if not identity:
            continue

        if isinstance(property_obj, dict):
            saved_property = dict(property_obj)
        else:
            saved_property = {
                "photo_urls": (
                    get_property_value(property_obj, "photo_urls") or []
                ),
                "is_demo": get_property_value(property_obj, "is_demo")
            }

        saved_property["id"] = identity["id"]
        saved_property["name"] = identity["name"]

        matched_properties.append(saved_property)

    context["matched_properties"] = matched_properties
    context["property_page_start"] = start_index

    buttons, next_index = build_property_buttons(
        properties,
        start_index
    )

    context["property_page_next_start"] = next_index

    await run_in_threadpool(
        conversation_flow_service.set_context,
        customer_id,
        context,
        STATE_COMPLETED
    )

    page_properties = properties[start_index:next_index]

    message = build_property_page_message(page_properties)

    text_status = await deliver_long_text_dm(
        customer_id,
        message,
        planned_actions
    )

    if text_status != "sent":
        return text_status

    if not buttons:
        return "sent"

    return await deliver_button_menu(
        customer_id,
        "Please select one of the properties listed above:",
        buttons,
        planned_actions
    )

def _normalise_natural_districts(value):
    supported = (
        "Salem",
        "Namakkal",
        "Coimbatore",
        "Trichy",
    )

    if isinstance(value, str):
        value = [value]

    if not isinstance(value, (list, tuple, set)):
        return []

    result = []

    for district in value:
        if not isinstance(district, str):
            continue

        matched = next(
            (
                item for item in supported
                if item.casefold() == district.strip().casefold()
            ),
            None
        )

        if matched and matched not in result:
            result.append(matched)

    return result


def _merge_natural_property_requirements(
    previous,
    extracted,
):
    previous = previous or {}
    extracted = extracted or {}

    merged = dict(previous)

    fields = (
        "property_type",
        "min_budget",
        "max_budget",
        "min_area",
        "max_area",
        "bhk",
        "expected_timeline",
        "max_budget_exclusive",
    )

    for field in fields:
        value = extracted.get(field)

        if value is not None:
            merged[field] = value

    old_districts = _normalise_natural_districts(
        previous.get("districts")
    )

    new_districts = _normalise_natural_districts(
        extracted.get("districts")
    )

    if extracted.get("flexible_location") is True:
        merged["districts"] = []
        merged["district"] = None
        merged["preferred_location"] = None
        merged["flexible_location"] = True

    elif new_districts:
        merged["districts"] = list(
            dict.fromkeys(old_districts + new_districts)
        )
        merged["district"] = (
            merged["districts"][0]
            if len(merged["districts"]) == 1
            else None
        )
        merged["flexible_location"] = False

    elif old_districts:
        merged["districts"] = old_districts
        merged["flexible_location"] = False

    else:
        merged["districts"] = []
        merged["flexible_location"] = bool(
            previous.get("flexible_location", False)
        )

    exact_area = extracted.get("exact_area_sqft")

    if exact_area is not None:
        merged["min_area"] = exact_area
        merged["max_area"] = exact_area

    return merged


def _get_price_number(property_obj):
    value = get_property_value(
        property_obj,
        "total_price"
    )

    if value is None:
        return None

    try:
        return float(
            str(value).replace(",", "").replace("₹", "").strip()
        )
    except (ValueError, TypeError):
        return None


async def handle_natural_property_enquiry(
    customer_id,
    message_text,
    history,
    context,
    planned_actions,
):
    previous_filters = context.get("property_filters") or {}

    try:
        extracted = await run_in_threadpool(
            ai_reply_service.interpret_property_enquiry,
            message_text,
            history,
            previous_filters,
        )
    except Exception:
        return (
            True,
            "failed",
            "Sorry, I couldn't understand that enquiry right now. "
            "Could you try describing the property you need?",
            "not_sent",
        )

    if not isinstance(extracted, dict):
        return True, "failed", (
            "Could you tell me what type of property you are looking for?"
        ), "not_sent"

    intent = extracted.get("intent")

    if intent in {"not_property_enquiry", "unclear"}:
        return False, None, None, None

    if extracted.get("unsupported_locations"):
        locations = ", ".join(
            extracted["unsupported_locations"]
        )

        return (
            True,
            "sent",
            (
                f"We currently serve Salem, Namakkal, "
                f"Coimbatore and Trichy only. "
                f"{locations} is outside our supported locations. "
                f"Which supported district would you prefer?"
            ),
            None,
        )

    if intent == "property_comparison":
        properties = context.get("matched_properties") or []

        if not properties:
            return (
                True,
                "sent",
                "Please tell me your property requirements first.",
                None,
            )

        priced_properties = [
            prop for prop in properties
            if _get_price_number(prop) is not None
        ]

        if not priced_properties:
            return (
                True,
                "sent",
                "I don't have confirmed prices to compare these properties.",
                None,
            )

        # The AI extracts the requested rank from phrases such as
        # "cheapest", "second cheapest" and "third cheapest".
        # Sort using verified total_price values from the matched records.
        comparison_order = extracted.get("comparison_order") or "cheapest"
        comparison_rank = extracted.get("comparison_rank") or 1

        try:
            comparison_rank = int(comparison_rank)
        except (TypeError, ValueError):
            comparison_rank = 1

        comparison_rank = max(1, comparison_rank)
        reverse_order = comparison_order == "most_expensive"
        ranked_properties = sorted(
            priced_properties,
            key=_get_price_number,
            reverse=reverse_order,
        )

        if comparison_rank > len(ranked_properties):
            ordinal_words = {
                1: "first", 2: "second", 3: "third",
                4: "fourth", 5: "fifth",
            }
            requested_rank = ordinal_words.get(
                comparison_rank, f"number {comparison_rank}"
            )
            return (
                True,
                "sent",
                (
                    f"I found only {len(ranked_properties)} matching "
                    f"property option(s) with confirmed prices, so I "
                    f"can't show the {requested_rank} one yet."
                ),
                None,
            )

        selected_property = ranked_properties[comparison_rank - 1]
        status = await deliver_property_page(
            customer_id,
            [selected_property],
            context,
            planned_actions,
        )

        return True, status, None, None

    merged = _merge_natural_property_requirements(
        previous_filters,
        extracted,
    )

    property_type = merged.get("property_type")

    async def save_enquiry_progress():
        merged["natural_language_enquiry"] = True
        context["property_filters"] = merged
        context["natural_language_enquiry"] = True

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_NATURAL_PROPERTY_ENQUIRY,
        )

    if not property_type:
        await save_enquiry_progress()
        return (
            True,
            "sent",
            "What type of property are you looking for: plot, apartment, villa, house or commercial property?",
            None,
        )

    service_id = PROPERTY_TYPE_SERVICE_IDS.get(property_type)

    if not service_id:
        await save_enquiry_progress()
        return (
            True,
            "sent",
            "Could you confirm the type of property you need?",
            None,
        )

    districts = merged.get("districts") or []
    flexible = merged.get("flexible_location", False)

    if not districts and not flexible:
        await save_enquiry_progress()
        return (
            True,
            "sent",
            "Which district do you prefer: Salem, Namakkal, Coimbatore or Trichy? You can also say Flexible location.",
            None,
        )

    if extracted.get("exact_area_sqft") is not None:
        merged["min_area"] = extracted["exact_area_sqft"]
        merged["max_area"] = extracted["exact_area_sqft"]

    merged["service_id"] = service_id
    merged["natural_language_enquiry"] = True

    context["property_filters"] = merged
    context["natural_language_enquiry"] = True

    try:
        properties = await run_in_threadpool(
            real_estate_service.find_properties_for_customer,
            merged,
        )
    except Exception:
        return (
            True,
            "failed",
            "Sorry, I couldn't search our property inventory right now. Please try again.",
            "not_sent",
        )

    if not properties:
        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_COMPLETED,
        )

        return (
            True,
            "sent",
            real_estate_service.format_property_message([]),
            None,
        )

    # "Below X" is strict (< X), while "under/up to X" is inclusive.
    # The repository's max-budget filter is inclusive, so apply the strict
    # boundary here after retrieving the database-backed matching records.
    if merged.get("max_budget_exclusive"):
        maximum_price = merged.get("max_budget")
        try:
            maximum_price = float(maximum_price)
        except (TypeError, ValueError):
            maximum_price = None

        if maximum_price is not None:
            properties = [
                prop for prop in properties
                if (
                    _get_price_number(prop) is not None
                    and _get_price_number(prop) < maximum_price
                )
            ]

    if not properties:
        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_COMPLETED,
        )
        return (
            True,
            "sent",
            "I couldn't find properties within that price range. "
            "Would you like to adjust your budget?",
            None,
        )

    status = await deliver_property_page(
        customer_id,
        properties,
        context,
        planned_actions,
    )

    return True, status, None, None


async def process_natural_property_message(
    customer_id,
    message_text,
    history,
    planned_actions,
    context=None,
):
    if context is None:
        context = await run_in_threadpool(
            conversation_flow_service.get_context,
            customer_id,
        )

    context = context or {}

    handled, delivery_status, ai_reply, reply_status = (
        await handle_natural_property_enquiry(
            customer_id,
            message_text,
            history,
            context,
            planned_actions,
        )
    )

    if not handled:
        return False, None, None, None

    if ai_reply:
        delivery_status = await deliver_text_dm(
            customer_id,
            ai_reply,
            planned_actions,
        )

    return (
        True,
        delivery_status,
        ai_reply,
        reply_status or "natural_property_enquiry_processed",
    )


# --------------------------------------------------
# QUESTION ENGINE
# --------------------------------------------------

def build_question_menu(question, context):
    question_id = question["id"]
    options = normalize_question_options(question)

    answer_type = str(
        question.get("answer_type", "SINGLE")
    ).upper()

    replies = []

    for index, option in enumerate(options):
        if option.casefold() == "other":
            continue

        replies.append({
            "title": short_title(option),
            "payload": f"SFQ|{question_id}|OPT|{index}"
        })

    if question.get("allow_other", False):
        replies.append({
            "title": "Other",
            "payload": f"SFQ|{question_id}|OTHER"
        })

    if answer_type == "MULTIPLE":
        replies.append({
            "title": "Done",
            "payload": f"SFQ|{question_id}|DONE"
        })

    if context.get("current_question_index", 0) > 0:
        replies.append({
            "title": "Back",
            "payload": "SFQ|BACK"
        })

    if question.get("allow_skip", False):
        replies.append({
            "title": "Skip",
            "payload": f"SFQ|{question_id}|SKIP"
        })

    return replies[:13]


def get_question_prompt(question, context):
    prompt = question["question_text"]

    if str(
        question.get("answer_type", "SINGLE")
    ).upper() == "MULTIPLE":
        selected = context.get("multi_selected", [])

        if selected:
            selected_text = ", ".join(selected)
            prompt += (
                f" Selected: {selected_text}. "
                "Choose more or tap Done."
            )

    return prompt


async def show_current_question(
    customer_id, context, planned_actions
):
    service_id = context.get("service_id")

    questions = await run_in_threadpool(
        database_knowledge.get_questions_for_service,
        service_id
    )

    index = context.get("current_question_index", 0)

    if index >= len(questions):
        # Keep the completed answers and index, but do not mark the
        # conversation completed until Instagram accepts the next-step menu.
        # This leaves the menu recoverable if delivery fails.
        context["awaiting_other"] = False
        context["multi_selected"] = []
        context["current_question_id"] = None

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_REQUIREMENTS
        )

        replies = [
            {"title": "See options", "payload": "SFNEXT|OPTIONS"},
            {"title": "Request quote", "payload": "SFNEXT|QUOTE"},
            {"title": "Start over", "payload": "SFNEXT|RESTART"}
        ]

        delivery_status = await deliver_quick_reply_menu(
            customer_id,
            "Thank you! I've saved your requirements. "
            "Would you like to see suitable options or request a quotation?",
            replies,
            planned_actions
        )

        if delivery_status == "sent":
            await run_in_threadpool(
                conversation_flow_service.set_context,
                customer_id,
                context,
                STATE_COMPLETED
            )

        return delivery_status

    question = questions[index]

    context["current_question_index"] = index
    context["current_question_id"] = question["id"]
    context["awaiting_other"] = False

    await run_in_threadpool(
        conversation_flow_service.set_context,
        customer_id,
        context,
        STATE_REQUIREMENTS
    )

    return await deliver_quick_reply_menu(
        customer_id,
        get_question_prompt(question, context),
        build_question_menu(question, context),
        planned_actions
    )


# --------------------------------------------------
# SAVE GUIDED ANSWERS
# --------------------------------------------------

async def persist_guided_answers(
    customer_id, context, questions
):
    answers = context.get("answers", {})

    lead = await run_in_threadpool(
        lead_capture.get_lead,
        customer_id
    )

    lead["interested_service"] = context.get("service_name")

    requirements = []
    required_features = []

    for question in questions:
        key = question["question_key"]

        if key not in answers:
            continue

        answer = answers[key]
        field = question.get("answer_field")

        if field == "requirements":
            requirements.append(
                f'{question["question_text"]}: {answer}'
            )

        elif field == "required_features":
            values = answer if isinstance(answer, list) else [answer]
            required_features.extend(
                str(value) for value in values if value
            )

        elif field in {
            "budget",
            "preferred_location",
            "contact_number",
            "current_crm",
            "expected_timeline"
        }:
            lead[field] = (
                ", ".join(answer)
                if isinstance(answer, list)
                else str(answer)
            )

        elif field in {"team_size", "daily_enquiries"}:
            if str(answer).strip().isdigit():
                lead[field] = int(answer)
            else:
                requirements.append(
                    f'{question["question_text"]}: {answer}'
                )

        elif field:
            requirements.append(
                f'{question["question_text"]}: {answer}'
            )

    lead["requirements"] = requirements
    lead["required_features"] = list(
        dict.fromkeys(required_features)
    )

    await run_in_threadpool(
        lead_repository.save_lead,
        lead
    )

    service_id = context.get("service_id")

    if service_id in PROPERTY_SERVICE_IDS:
        context["property_filters"] = (
            property_requirements_mapper.map_answers(
                service_id,
                answers
            )
        )

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_REQUIREMENTS
        )


# --------------------------------------------------
# QUESTION NAVIGATION
# --------------------------------------------------

async def advance_question(
    customer_id, context, planned_actions
):
    context["current_question_index"] = (
        context.get("current_question_index", 0) + 1
    )

    context["multi_selected"] = []
    context["awaiting_other"] = False

    return await show_current_question(
        customer_id,
        context,
        planned_actions
    )


async def start_service_questions(
    customer_id, payload, planned_actions
):
    service_id = SERVICE_IDS.get(payload)
    service_name = get_category_name(payload)

    if not service_id or not service_name:
        return "unknown_service"

    questions = await run_in_threadpool(
        database_knowledge.get_questions_for_service,
        service_id
    )

    if not questions:
        await deliver_text_dm(
            customer_id,
            "Sorry, I couldn't load the questions for this service. "
            "Please try again later.",
            planned_actions
        )
        return "no_service_questions"

    await run_in_threadpool(
        lead_capture.update_lead,
        customer_id,
        "interested_service",
        service_name
    )

    context = {
        "service_id": service_id,
        "service_name": service_name,
        "current_question_index": 0,
        "current_question_id": questions[0]["id"],
        "answers": {},
        "multi_selected": [],
        "awaiting_other": False
    }

    await run_in_threadpool(
        conversation_flow_service.set_context,
        customer_id,
        context,
        STATE_REQUIREMENTS
    )

    return await show_current_question(
        customer_id,
        context,
        planned_actions
    )


# --------------------------------------------------
# AI-ASSISTED REQUIREMENT ANSWER HANDLING
# --------------------------------------------------

async def handle_free_text_requirement_answer(
    customer_id,
    message_text,
    context,
    question,
    questions,
    history,
    planned_actions
):
    """
    Interpret a natural-language answer using the existing AI service.

    The AI result is validated by ai_reply_service before this function
    saves anything. Unrelated questions do not advance the questionnaire.
    """

    interpretation = await run_in_threadpool(
        ai_reply_service.interpret_requirement_answer,
        message_text,
        question,
        context.get("service_id"),
        context.get("answers", {})
    )

    status = interpretation.get("status")
    reply = make_one_line_reply(
        interpretation.get("reply")
        or "Could you please clarify your answer?"
    )

    # ----------------------------------------------
    # UNRELATED QUESTION
    # ----------------------------------------------

    if status == "unrelated_question":
        answer = await run_in_threadpool(
            ai_reply_service.generate_reply,
            message_text,
            history,
            customer_id
        )

        answer = make_one_line_reply(answer)

        answer_status = await deliver_text_dm(
            customer_id,
            answer,
            planned_actions
        )

        if answer_status != "sent":
            return answer_status, answer, "unrelated_question_answer_failed"

        question_status = await show_current_question(
            customer_id,
            context,
            planned_actions
        )

        return (
            question_status,
            answer,
            "unrelated_question_answered_question_preserved"
        )

    # ----------------------------------------------
    # UNCLEAR OR UNSUPPORTED LOCATION
    # ----------------------------------------------

    if status in {"unclear", "unsupported_location"}:
        reply_status = await deliver_text_dm(
            customer_id,
            reply,
            planned_actions
        )

        if reply_status != "sent":
            return reply_status, reply, f"{status}_reply_failed"

        question_status = await show_current_question(
            customer_id,
            context,
            planned_actions
        )

        return (
            question_status,
            reply,
            f"{status}_question_preserved"
        )

    # ----------------------------------------------
    # INVALID AI STATUS
    # ----------------------------------------------

    if status != "answer":
        fallback = (
            "I couldn't understand that answer. "
            "Could you please try again?"
        )

        delivery_status = await deliver_text_dm(
            customer_id,
            fallback,
            planned_actions
        )

        if delivery_status == "sent":
            delivery_status = await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        return delivery_status, fallback, "invalid_ai_answer"

    # ----------------------------------------------
    # VALIDATE ANSWER VALUES AGAIN
    # ----------------------------------------------

    selected_options = interpretation.get("selected_options") or []
    answer_value = interpretation.get("value")

    options = normalize_question_options(question)

    valid_selected_options = [
        option
        for option in selected_options
        if isinstance(option, str) and option in options
    ]

    if len(valid_selected_options) != len(selected_options):
        fallback = "Please choose from the available options."

        delivery_status = await deliver_text_dm(
            customer_id,
            fallback,
            planned_actions
        )

        if delivery_status == "sent":
            delivery_status = await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        return delivery_status, fallback, "invalid_selected_option"

    answer_type = str(
        question.get("answer_type", "SINGLE")
    ).upper()

    # ----------------------------------------------
    # MULTIPLE-SELECTION QUESTION
    # ----------------------------------------------

    if answer_type == "MULTIPLE":
        selected = context.get("multi_selected", [])

        for option in valid_selected_options:
            if option not in selected:
                selected.append(option)

        if isinstance(answer_value, str) and answer_value.strip():
            if not question.get("allow_other", False):
                fallback = (
                    "Please choose from the available options "
                    "or select Other if it is available."
                )

                delivery_status = await deliver_text_dm(
                    customer_id,
                    fallback,
                    planned_actions
                )

                if delivery_status == "sent":
                    delivery_status = await show_current_question(
                        customer_id,
                        context,
                        planned_actions
                    )

                return delivery_status, fallback, "other_answer_not_allowed"

            if answer_value.strip() not in selected:
                selected.append(answer_value.strip())

        if not selected:
            delivery_status = await deliver_text_dm(
                customer_id,
                reply,
                planned_actions
            )

            if delivery_status == "sent":
                delivery_status = await show_current_question(
                    customer_id,
                    context,
                    planned_actions
                )

            return delivery_status, reply, "empty_multiple_answer"

        context["multi_selected"] = selected

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_REQUIREMENTS
        )

        delivery_status = await show_current_question(
            customer_id,
            context,
            planned_actions
        )

        return (
            delivery_status,
            "Selection saved. You can choose more options or tap Done.",
            "multiple_selection_saved_by_ai"
        )

    # ----------------------------------------------
    # SINGLE-SELECTION QUESTION
    # ----------------------------------------------

    if answer_type != "MULTIPLE" and len(valid_selected_options) > 1:
        fallback = "Please select one option for this question."

        delivery_status = await deliver_text_dm(
            customer_id,
            fallback,
            planned_actions
        )

        if delivery_status == "sent":
            delivery_status = await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        return delivery_status, fallback, "multiple_options_for_single_question"

    if valid_selected_options:
        answer = valid_selected_options[0]

    elif isinstance(answer_value, str) and answer_value.strip():
        if options and not question.get("allow_other", False):
            fallback = "Please choose from the available options."

            delivery_status = await deliver_text_dm(
                customer_id,
                fallback,
                planned_actions
            )

            if delivery_status == "sent":
                delivery_status = await show_current_question(
                    customer_id,
                    context,
                    planned_actions
                )

            return delivery_status, fallback, "free_text_not_allowed"

        answer = answer_value.strip()

    else:
        fallback = "Could you please provide a little more detail?"

        delivery_status = await deliver_text_dm(
            customer_id,
            fallback,
            planned_actions
        )

        if delivery_status == "sent":
            delivery_status = await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        return delivery_status, fallback, "empty_single_answer"

    # ----------------------------------------------
    # SAVE VALID SINGLE ANSWER
    # ----------------------------------------------

    context.setdefault("answers", {})[
        question["question_key"]
    ] = answer

    await persist_guided_answers(
        customer_id,
        context,
        questions
    )

    delivery_status = await advance_question(
        customer_id,
        context,
        planned_actions
    )

    return (
        delivery_status,
        "Thanks! I've understood and saved your answer.",
        "free_text_answer_saved_by_ai"
    )


# --------------------------------------------------
# HANDLE QUESTION BUTTON SELECTIONS
# --------------------------------------------------

async def handle_question_payload(
    customer_id, payload, planned_actions
):
    context = await run_in_threadpool(
        conversation_flow_service.get_context,
        customer_id
    )

    if not context or not context.get("service_id"):
        return "missing_conversation_context"

    questions = await run_in_threadpool(
        database_knowledge.get_questions_for_service,
        context["service_id"]
    )

    index = context.get("current_question_index", 0)
    parts = payload.split("|")

    if payload == "SFQ|BACK":
        if index > 0:
            context["current_question_index"] = index - 1
            context["multi_selected"] = []
            context["awaiting_other"] = False

            return await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        return "already_at_first_question"

    if len(parts) < 3 or parts[0] != "SFQ":
        return "invalid_question_payload"

    try:
        payload_question_id = int(parts[1])
    except ValueError:
        return "invalid_question_id"

    # The quick-reply payload identifies the question that Instagram showed
    # to the customer. Prefer the saved current_question_id over the numeric
    # list index: the index can become out of sync while the displayed
    # question ID remains correct.
    saved_question_id = context.get("current_question_id")

    if saved_question_id is not None:
        try:
            saved_question_id = int(saved_question_id)
        except (TypeError, ValueError):
            return "invalid_saved_question_id"

        if payload_question_id != saved_question_id:
            return "stale_question_selection"

        question_index = next(
            (
                position
                for position, item in enumerate(questions)
                if int(item["id"]) == saved_question_id
            ),
            None
        )

        if question_index is None:
            return "current_question_not_found"

        index = question_index
        context["current_question_index"] = index
        question = questions[index]

    else:
        # Compatibility for older conversation rows created before
        # current_question_id was stored.
        if index >= len(questions):
            # The final answer may already be saved even if the completion
            # menu was not delivered. Allow a later event to retry it.
            return await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        question = questions[index]

        if payload_question_id != int(question["id"]):
            return "stale_question_selection"

    action = parts[2]

    if action == "OTHER":
        if not question.get("allow_other", False):
            return "other_not_allowed"

        context["awaiting_other"] = True

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_REQUIREMENTS
        )

        return await deliver_text_dm(
            customer_id,
            "Please type your answer.",
            planned_actions
        )

    if action == "SKIP":
        if not question.get("allow_skip", False):
            return "skip_not_allowed"

        return await advance_question(
            customer_id,
            context,
            planned_actions
        )

    if action == "DONE":
        if str(
            question.get("answer_type", "SINGLE")
        ).upper() != "MULTIPLE":
            return "done_not_valid_for_question"

        selected = context.get("multi_selected", [])

        if not selected:
            return await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        context.setdefault("answers", {})[
            question["question_key"]
        ] = selected

        await persist_guided_answers(
            customer_id,
            context,
            questions
        )

        return await advance_question(
            customer_id,
            context,
            planned_actions
        )

    if action == "OPT" and len(parts) == 4:
        try:
            option_index = int(parts[3])
        except ValueError:
            return "invalid_option_index"

        options = normalize_question_options(question)

        if option_index < 0 or option_index >= len(options):
            return "option_not_found"

        selected_option = options[option_index]

        if selected_option.casefold() == "other":
            if not question.get("allow_other", False):
                return "other_not_allowed"

            context["awaiting_other"] = True

            await run_in_threadpool(
                conversation_flow_service.set_context,
                customer_id,
                context,
                STATE_REQUIREMENTS
            )

            return await deliver_text_dm(
                customer_id,
                "Please type your answer.",
                planned_actions
            )

        if str(
            question.get("answer_type", "SINGLE")
        ).upper() == "MULTIPLE":
            selected = context.get("multi_selected", [])

            if selected_option not in selected:
                selected.append(selected_option)

            context["multi_selected"] = selected

            return await show_current_question(
                customer_id,
                context,
                planned_actions
            )

        context.setdefault("answers", {})[
            question["question_key"]
        ] = selected_option

        await persist_guided_answers(
            customer_id,
            context,
            questions
        )

        return await advance_question(
            customer_id,
            context,
            planned_actions
        )

    return "unknown_question_action"


# --------------------------------------------------
# HANDLE PROPERTY SELECTIONS
# --------------------------------------------------

async def handle_property_payload(
    customer_id, payload, planned_actions
):
    parts = payload.split("|")

    context = await run_in_threadpool(
        conversation_flow_service.get_context,
        customer_id
    )

    if not context:
        return "missing_conversation_context"

    if len(parts) == 3 and parts[1] == "SELECT":
        selected_property_id = parts[2]

        matched_properties = context.get(
            "matched_properties", []
        )

        selected_property = next(
            (
                item for item in matched_properties
                if str(item.get("id")) == selected_property_id
            ),
            None
        )

        if not selected_property:
            return await deliver_text_dm(
                customer_id,
                "Sorry, this property selection is no longer available. "
                "Please request the options again.",
                planned_actions
            )

        context["selected_property"] = selected_property
        context["quotation_requested"] = False
        context["gallery_index"] = 0

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_COMPLETED
        )

        return await deliver_button_menu(
            customer_id,
            (
                f"You selected {selected_property['name']}. "
                "Would you like to view illustrative demo photos, "
                "request a quotation, or see other options?"
            ),
            [
                {
                    "title": "View demo photos",
                    "payload": "SFPROP|GALLERY"
                },
                {
                    "title": "Request quotation",
                    "payload": "SFPROP|QUOTE"
                },
                {
                    "title": "See other options",
                    "payload": "SFPROP|MORE"
                }
            ],
            planned_actions
        )

    if len(parts) == 2 and parts[1] == "GALLERY":
        if not context.get("selected_property"):
            return await deliver_text_dm(
                customer_id,
                "Please select a property before viewing its demo gallery.",
                planned_actions
            )

        context["gallery_index"] = 0

        return await deliver_property_gallery(
            customer_id,
            context,
            planned_actions,
            start_index=0
        )

    if len(parts) == 2 and parts[1] == "MORE_PHOTOS":
        if not context.get("selected_property"):
            return await deliver_text_dm(
                customer_id,
                "Please select a property before viewing more demo photos.",
                planned_actions
            )

        return await deliver_property_gallery(
            customer_id,
            context,
            planned_actions,
            start_index=context.get("gallery_index", 0)
        )

    if len(parts) == 2 and parts[1] == "QUOTE":
        selected_property = context.get("selected_property")

        if not selected_property:
            return await deliver_text_dm(
                customer_id,
                "Please select a property first.",
                planned_actions
            )

        quote_delivery_status = await deliver_text_dm(
            customer_id,
            (
                f"Thank you! Your quotation request for "
                f"{selected_property['name']} has been recorded. "
                "Our team can review your requirements and assist you. "
                "This is a request only, not a confirmed quotation or booking."
            ),
            planned_actions
        )

        # Ask about a site visit only after the quotation confirmation
        # message has actually been delivered for this selected property.
        if quote_delivery_status != "sent":
            return quote_delivery_status

        context["quotation_requested"] = True
        context["site_visit_requested"] = False
        context["site_visit_declined"] = False

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_COMPLETED
        )

        return await deliver_quick_reply_menu(
            customer_id,
            "Would you also like to arrange a site visit for this property?",
            [
                {"title": "Yes", "payload": "SFVISIT|YES"},
                {"title": "No", "payload": "SFVISIT|NO"}
            ],
            planned_actions
        )

    if len(parts) == 2 and parts[1] == "MORE":
        service_id = context.get("service_id")
        filters = context.get("property_filters")

        if service_id not in PROPERTY_SERVICE_IDS or not filters:
            return await deliver_text_dm(
                customer_id,
                "Please complete your property requirements before "
                "requesting more options.",
                planned_actions
            )

        properties = await run_in_threadpool(
            real_estate_service.find_properties_for_customer,
            filters
        )

        next_index = context.get(
            "property_page_next_start", 0
        )

        if not properties or next_index >= len(properties):
            return await deliver_text_dm(
                customer_id,
                "There are no more matching demo properties to display.",
                planned_actions
            )

        return await deliver_property_page(
            customer_id,
            properties,
            context,
            planned_actions,
            start_index=next_index
        )

    return "unknown_property_action"


# --------------------------------------------------
# SITE-VISIT REQUEST HANDLING
# --------------------------------------------------

async def handle_site_visit_payload(
    customer_id, payload, planned_actions
):
    context = await run_in_threadpool(
        conversation_flow_service.get_context,
        customer_id
    )

    if (
        not context
        or not context.get("quotation_requested")
        or not context.get("selected_property")
    ):
        return await deliver_text_dm(
            customer_id,
            "Please select a property and request its quotation before "
            "arranging a site visit.",
            planned_actions
        )

    parts = payload.split("|")
    action = parts[1].strip().upper() if len(parts) > 1 else ""
    selected_property = context["selected_property"]

    if action == "YES":
        context["site_visit_requested"] = True
        context["site_visit_declined"] = False

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_SITE_VISIT_DATE
        )

        return await deliver_text_dm(
            customer_id,
            (
                f"Great! Let's arrange a visit to "
                f"{selected_property.get('name', 'this property')}.\n"
                "Please enter your preferred visit date in DD-MM-YYYY format.\n"
                "Example: 28-11-2026"
            ),
            planned_actions
        )

    if action == "NO":
        context["site_visit_requested"] = False
        context["site_visit_declined"] = True

        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_COMPLETED
        )

        return await deliver_text_dm(
            customer_id,
            "No problem! Your quotation request remains recorded. "
            "Thank you for your interest.",
            planned_actions
        )

    if action == "MANUAL":
        context["site_visit_requested"] = True
        await run_in_threadpool(
            conversation_flow_service.set_context,
            customer_id,
            context,
            STATE_SITE_VISIT_DATETIME
        )
        return await deliver_text_dm(
            customer_id,
            "Please type your preferred date and time in "
            "DD-MM-YYYY HH:MM format. Example: 28-11-2026 10:30",
            planned_actions
        )

    if action == "SLOT" and len(parts) == 3:
        try:
            preferred_visit_at = datetime.fromisoformat(parts[2])
            if preferred_visit_at.tzinfo is None:
                preferred_visit_at = preferred_visit_at.replace(
                    tzinfo=ZoneInfo("Asia/Kolkata")
                )
            if preferred_visit_at.minute != 0:
                raise ValueError("Please select one of the displayed hourly slots.")

            property_id = int(selected_property.get("id"))
            india_timezone = ZoneInfo("Asia/Kolkata")
            local_slot = preferred_visit_at.astimezone(india_timezone)
            available_slots = await run_in_threadpool(
                site_visit_service.get_available_slots,
                property_id,
                local_slot.date()
            )
            selected_slot_start = local_slot.replace(
                minute=0, second=0, microsecond=0
            )

            if not any(
                item["slot"] == selected_slot_start
                for item in available_slots
            ):
                raise ValueError(
                    "That time slot is no longer available. "
                    "Please choose another date to see updated slots."
                )

            booking = await run_in_threadpool(
                site_visit_service.create_booking,
                customer_id,
                property_id,
                preferred_visit_at.astimezone(timezone.utc)
            )

            context["site_visit_booking_id"] = booking["id"]
            context["site_visit_booking_status"] = booking["booking_status"]
            context["site_visit_preferred_at"] = preferred_visit_at.isoformat()
            await run_in_threadpool(
                conversation_flow_service.set_context,
                customer_id,
                context,
                STATE_COMPLETED
            )

            display_visit_time = preferred_visit_at.strftime("%d-%m-%Y %I:%M %p")
            if booking.get("duplicate"):
                message = (
                    f"Your site-visit request for {selected_property.get('name', 'this property')} "
                    f"on {display_visit_time} is already recorded. "
                    "Our team will contact you to confirm the visit."
                )
            else:
                message = (
                    f"Thank you! Your site-visit request for {selected_property.get('name', 'this property')} "
                    f"on {display_visit_time} has been recorded. "
                    "Our team will contact you to confirm the visit. "
                    "This is a request, not a confirmed appointment."
                )
            message = append_property_broker_details(message, booking)
            return await deliver_text_dm(customer_id, message, planned_actions)

        except (ValueError, TypeError) as error:
            error_message = str(error) or (
                "That slot could not be selected. Please choose another available slot."
            )

            if (
                "fully booked" in error_message.casefold()
                or "no longer available" in error_message.casefold()
            ):
                await run_in_threadpool(
                    conversation_flow_service.set_context,
                    customer_id,
                    context,
                    STATE_SITE_VISIT_DATE
                )
                error_message += (
                    " Please enter another date in DD-MM-YYYY format "
                    "so I can show the latest availability."
                )

            return await deliver_text_dm(
                customer_id,
                error_message,
                planned_actions
            )

    return "unknown_site_visit_action"


# --------------------------------------------------
# INSTAGRAM WEBHOOK
# --------------------------------------------------
@router.get("/instagram")
async def verify_instagram_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(
        default=None,
        alias="hub.verify_token"
    ),
    hub_challenge: str | None = Query(
        default=None,
        alias="hub.challenge"
    ),
):
    if (
        hub_mode == "subscribe"
        and hub_verify_token
        and hub_verify_token == settings.META_VERIFY_TOKEN
        and hub_challenge
    ):
        return PlainTextResponse(content=hub_challenge)

    raise HTTPException(
        status_code=403,
        detail="Webhook verification failed"
    )
@router.post("/instagram")
async def receive_webhook(request: Request):
    payload = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not verify_meta_signature(payload, signature):
        raise HTTPException(
            status_code=403,
            detail="Invalid webhook signature"
        )

    try:
        data = await request.json()
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON payload"
        )

    planned_actions = []

    # --------------------------------------------------
    # 1. COMMENT PROCESSING
    # --------------------------------------------------

    processing_result = comment_processor.process_event(
        data,
        keyword="price"
    )

    for result in processing_result["results"]:
        comment_id = result["comment_id"]
        commenter_id = result.get("commenter_id")
        comment_text = result["comment_text"]

        if commenter_id == settings.INSTAGRAM_ACCOUNT_ID:
            result["reply_status"] = "own_comment_ignored"
            event_store.mark_processed(comment_id)
            continue

        if event_store.is_processed(comment_id):
            result["reply_status"] = "duplicate_ignored"
            continue

        if not result["matched"]:
            result["reply_status"] = "keyword_not_matched"
            event_store.mark_processed(comment_id)
            continue

        try:
            history = (
                conversation_memory.get_history(commenter_id)
                if commenter_id else []
            )

            public_reply = await run_in_threadpool(
                ai_reply_service.generate_comment_reply,
                comment_text
            )

            private_reply = await run_in_threadpool(
                ai_reply_service.generate_reply,
                comment_text,
                history,
                commenter_id
            )

            if commenter_id:
                conversation_memory.add_message(
                    commenter_id, "user", comment_text
                )
                conversation_memory.add_message(
                    commenter_id, "assistant", private_reply
                )

            result["public_ai_reply"] = public_reply
            result["private_ai_reply"] = private_reply

            if settings.PUBLIC_COMMENT_REPLY_ENABLED:
                try:
                    response = await instagram_service.send_public_comment_reply(
                        comment_id=comment_id,
                        message=public_reply
                    )
                    result["public_reply_status"] = "sent"
                    result["public_reply_response"] = response
                except Exception as error:
                    result["public_reply_status"] = "failed"
                    result["public_reply_error"] = str(error)
            else:
                result["public_reply_status"] = (
                    "generated_test_mode_not_sent"
                )

            if settings.PRIVATE_REPLY_ENABLED:
                try:
                    response = await private_reply_service.send_private_reply(
                        comment_id=comment_id,
                        message=private_reply
                    )
                    result["private_reply_status"] = "sent"
                    result["private_reply_response"] = response
                except Exception as error:
                    result["private_reply_status"] = "failed"
                    result["private_reply_error"] = str(error)
            else:
                result["private_reply_status"] = (
                    "generated_test_mode_not_sent"
                )

            result["reply_status"] = "ai_responses_generated"
            event_store.mark_processed(comment_id)

        except Exception as error:
            result["reply_status"] = "generation_failed_test_mode"
            result["error"] = str(error)

    # --------------------------------------------------
    # 2. BUTTON AND QUICK-REPLY PROCESSING
    # --------------------------------------------------

    postbacks = extract_postbacks(data)
    postback_results = []

    for item in postbacks:
        customer_id = item["sender_id"]
        selected_payload = item.get("payload")
        message_id = item.get("message_id")

        if not customer_id:
            continue

        if str(customer_id) == str(settings.INSTAGRAM_ACCOUNT_ID):
            postback_results.append({
                **item,
                "status": "own_postback_ignored"
            })
            continue

        event_key = (
            message_id
            or f'PB:{customer_id}:{selected_payload}:{item.get("timestamp")}'
        )

        if event_store.is_processed(event_key):
            postback_results.append({
                **item,
                "status": "duplicate_ignored"
            })
            continue

        try:
            if selected_payload == "SELECT_REAL_ESTATE":
                delivery_status = await deliver_category_menus(
                    customer_id,
                    "🏡 Choose your real estate service:",
                    REAL_ESTATE_CATEGORIES,
                    planned_actions
                )

                if delivery_status == "sent":
                    await run_in_threadpool(
                        conversation_flow_service.set_state,
                        customer_id,
                        STATE_REAL_ESTATE
                    )

                status = "real_estate_menu_processed"

            elif (
                selected_payload
                and selected_payload.startswith("SFQ|")
            ):
                delivery_status = await handle_question_payload(
                    customer_id,
                    selected_payload,
                    planned_actions
                )
                status = "guided_question_processed"

            elif (
                selected_payload
                and selected_payload.startswith("SFVISIT|")
            ):
                delivery_status = await handle_site_visit_payload(
                    customer_id,
                    selected_payload,
                    planned_actions
                )
                status = "site_visit_choice_processed"

            elif (
                selected_payload
                and selected_payload.startswith("SFPROP|")
            ):
                delivery_status = await handle_property_payload(
                    customer_id,
                    selected_payload,
                    planned_actions
                )
                status = "property_selection_processed"

            elif (
                selected_payload
                and selected_payload.startswith("SFNEXT|")
            ):
                action = selected_payload.split("|", 1)[1]

                if action == "RESTART":
                    await run_in_threadpool(
                        conversation_flow_service.clear_state,
                        customer_id
                    )

                    delivery_status = await deliver_button_menu(
                        customer_id,
                        WELCOME_MESSAGE,
                        WELCOME_BUTTONS,
                        planned_actions
                    )

                    if delivery_status == "sent":
                        await run_in_threadpool(
                            conversation_flow_service.set_state,
                            customer_id,
                            STATE_WELCOME
                        )

                elif action == "OPTIONS":
                    context = await run_in_threadpool(
                        conversation_flow_service.get_context,
                        customer_id
                    )

                    if (
                        context
                        and context.get("service_id") in PROPERTY_SERVICE_IDS
                        and context.get("property_filters")
                    ):
                        filters = context["property_filters"]

                        properties = await run_in_threadpool(
                            real_estate_service.find_properties_for_customer,
                            filters
                        )

                        if properties:
                            delivery_status = await deliver_property_page(
                                customer_id,
                                properties,
                                context,
                                planned_actions,
                                start_index=0
                            )
                        else:
                            delivery_status = await deliver_text_dm(
                                customer_id,
                                "I couldn't find matching demo inventory "
                                "for those requirements. Would you like to "
                                "adjust your location, budget, or property size?",
                                planned_actions
                            )
                    else:
                        delivery_status = await deliver_text_dm(
                            customer_id,
                            "Your requirements are saved. Our team can help "
                            "you explore suitable options.",
                            planned_actions
                        )

                elif action == "QUOTE":
                    delivery_status = await deliver_text_dm(
                        customer_id,
                        "Thanks! Your requirements are saved. Our team can "
                        "review them and help prepare a quotation.",
                        planned_actions
                    )

                else:
                    delivery_status = "unknown_next_step"

                status = "next_step_processed"

            else:
                category_name = get_category_name(selected_payload)

                if not category_name:
                    postback_results.append({
                        **item,
                        "status": "unknown_payload"
                    })
                    event_store.mark_processed(event_key)
                    continue

                delivery_status = await start_service_questions(
                    customer_id,
                    selected_payload,
                    planned_actions
                )

                status = "service_questions_started"

                conversation_memory.add_message(
                    customer_id,
                    "user",
                    f"Selected service: {category_name}"
                )

            postback_results.append({
                **item,
                "status": status,
                "delivery_status": delivery_status
            })

            event_store.mark_processed(event_key)

        except Exception as error:
            postback_results.append({
                **item,
                "status": "processing_failed",
                "error": str(error)
            })

    # --------------------------------------------------
    # 3. NORMAL INCOMING DMS
    # --------------------------------------------------

    dm_messages = dm_processor.extract_messages(data)
    dm_results = []

    for message in dm_messages:
        message_id = message["message_id"]
        customer_id = message["sender_id"]
        message_text = message["message_text"]

        if str(customer_id) == str(settings.INSTAGRAM_ACCOUNT_ID):
            dm_results.append({
                **message,
                "reply_status": "own_message_ignored"
            })
            continue

        if event_store.is_processed(message_id):
            dm_results.append({
                **message,
                "reply_status": "duplicate_ignored"
            })
            continue

        try:
            current_state = await run_in_threadpool(
                conversation_flow_service.get_state,
                customer_id
            )

            normalized_text = " ".join(
                message_text.strip().lower().split()
            )

            is_greeting = normalized_text in GREETING_WORDS

            history = conversation_memory.get_history(customer_id)

            if is_greeting:
                await run_in_threadpool(
                    conversation_flow_service.clear_state,
                    customer_id
                )

                delivery_status = await deliver_button_menu(
                    customer_id,
                    WELCOME_MESSAGE,
                    WELCOME_BUTTONS,
                    planned_actions
                )

                if delivery_status == "sent":
                    await run_in_threadpool(
                        conversation_flow_service.set_state,
                        customer_id,
                        STATE_WELCOME
                    )

                ai_reply = WELCOME_MESSAGE
                reply_status = "welcome_template_sent"

            elif current_state is None:
                (
                    handled,
                    delivery_status,
                    ai_reply,
                    reply_status,
                ) = await process_natural_property_message(
                    customer_id,
                    message_text,
                    history,
                    planned_actions,
                )

                if not handled:
                    delivery_status = await deliver_button_menu(
                        customer_id,
                        WELCOME_MESSAGE,
                        WELCOME_BUTTONS,
                        planned_actions
                    )

                    if delivery_status == "sent":
                        await run_in_threadpool(
                            conversation_flow_service.set_state,
                            customer_id,
                            STATE_WELCOME
                        )

                    ai_reply = WELCOME_MESSAGE
                    reply_status = "welcome_template_sent"

            elif current_state == STATE_WELCOME:
                (
                    handled,
                    delivery_status,
                    ai_reply,
                    reply_status,
                ) = await process_natural_property_message(
                    customer_id,
                    message_text,
                    history,
                    planned_actions,
                )

                if not handled:
                    delivery_status = await resend_current_menu(
                        customer_id,
                        current_state,
                        planned_actions
                    )

                    ai_reply = (
                        "Please tap the Real Estate button above to explore "
                        "all our property services."
                    )
                    reply_status = "welcome_menu_resent"

            elif current_state == STATE_REAL_ESTATE:
                (
                    handled,
                    delivery_status,
                    ai_reply,
                    reply_status,
                ) = await process_natural_property_message(
                    customer_id,
                    message_text,
                    history,
                    planned_actions,
                )

                if not handled:
                    delivery_status = await resend_current_menu(
                        customer_id,
                        current_state,
                        planned_actions
                    )

                    ai_reply = "Please select one of the available services."
                    reply_status = "category_menu_resent"

            elif current_state == STATE_NATURAL_PROPERTY_ENQUIRY:
                (
                    handled,
                    delivery_status,
                    ai_reply,
                    reply_status,
                ) = await process_natural_property_message(
                    customer_id,
                    message_text,
                    history,
                    planned_actions,
                )

                if not handled:
                    ai_reply = (
                        "Please tell me the property type and preferred "
                        "district so I can find suitable options."
                    )
                    delivery_status = await deliver_text_dm(
                        customer_id,
                        ai_reply,
                        planned_actions,
                    )
                    reply_status = "natural_property_details_needed"

            # ------------------------------------------
            # REQUIREMENTS HANDLING
            # ------------------------------------------

            elif current_state == STATE_REQUIREMENTS:
                context = await run_in_threadpool(
                    conversation_flow_service.get_context,
                    customer_id
                )

                if not context or not context.get("service_id"):
                    delivery_status = await deliver_text_dm(
                        customer_id,
                        "Sorry, your enquiry session could not be found. "
                        "Please type Hi to start again.",
                        planned_actions
                    )

                    ai_reply = (
                        "Your enquiry session could not be found. "
                        "Please type Hi to start again."
                    )
                    reply_status = "missing_requirement_context"

                else:
                    questions = await run_in_threadpool(
                        database_knowledge.get_questions_for_service,
                        context["service_id"]
                    )

                    question_index = context.get(
                        "current_question_index", 0
                    )

                    if question_index >= len(questions):
                        delivery_status = await show_current_question(
                            customer_id,
                            context,
                            planned_actions
                        )

                        ai_reply = "Your requirements are being processed."
                        reply_status = "requirements_completed"

                    else:
                        question = questions[question_index]
                        answer_text = message_text.strip()

                        # Explicit Other selection: keep the current
                        # question active and interpret the typed answer.
                        if (
                            not context.get("awaiting_other")
                            and answer_text.casefold() == "other"
                        ):
                            if question.get("allow_other", False):
                                context["awaiting_other"] = True

                                await run_in_threadpool(
                                    conversation_flow_service.set_context,
                                    customer_id,
                                    context,
                                    STATE_REQUIREMENTS
                                )

                                delivery_status = await deliver_text_dm(
                                    customer_id,
                                    "Please type your answer.",
                                    planned_actions
                                )

                                ai_reply = "Please type your answer."
                                reply_status = "awaiting_other_answer"

                            else:
                                delivery_status = await show_current_question(
                                    customer_id,
                                    context,
                                    planned_actions
                                )

                                ai_reply = (
                                    "Please choose one of the available options."
                                )
                                reply_status = "other_not_allowed"

                        else:
                            options = normalize_question_options(question)

                            # Exact database option matches do not need
                            # an AI call.
                            matched_option = None

                            if not context.get("awaiting_other"):
                                matched_option = next(
                                    (
                                        option for option in options
                                        if option.casefold()
                                        == answer_text.casefold()
                                        and option.casefold() != "other"
                                    ),
                                    None
                                )

                            if matched_option is not None:
                                answer_type = str(
                                    question.get(
                                        "answer_type", "SINGLE"
                                    )
                                ).upper()

                                if answer_type == "MULTIPLE":
                                    selected = context.get(
                                        "multi_selected", []
                                    )

                                    if matched_option not in selected:
                                        selected.append(matched_option)

                                    context["multi_selected"] = selected

                                    await run_in_threadpool(
                                        conversation_flow_service.set_context,
                                        customer_id,
                                        context,
                                        STATE_REQUIREMENTS
                                    )

                                    delivery_status = await show_current_question(
                                        customer_id,
                                        context,
                                        planned_actions
                                    )

                                    ai_reply = (
                                        "Selection saved. You can choose "
                                        "more options or tap Done."
                                    )

                                    reply_status = "multiple_selection_saved"

                                else:
                                    context.setdefault("answers", {})[
                                        question["question_key"]
                                    ] = matched_option

                                    await persist_guided_answers(
                                        customer_id,
                                        context,
                                        questions
                                    )

                                    delivery_status = await advance_question(
                                        customer_id,
                                        context,
                                        planned_actions
                                    )

                                    ai_reply = "Thanks! I've saved your answer."
                                    reply_status = "option_answer_saved"

                            else:
                                # Natural-language answer, unrelated
                                # question, or unclear response.
                                (
                                    delivery_status,
                                    ai_reply,
                                    reply_status
                                ) = await handle_free_text_requirement_answer(
                                    customer_id,
                                    answer_text,
                                    context,
                                    question,
                                    questions,
                                    history,
                                    planned_actions
                                )

            # ------------------------------------------
            # SITE-VISIT DATE/TIME COLLECTION
            # ------------------------------------------

            elif current_state == STATE_SITE_VISIT_DATE:
                context = await run_in_threadpool(
                    conversation_flow_service.get_context,
                    customer_id
                )
                selected_property = context.get("selected_property") if context else None

                if (
                    not context
                    or not context.get("quotation_requested")
                    or not context.get("site_visit_requested")
                    or not selected_property
                ):
                    ai_reply = (
                        "Your site-visit request session could not be found. "
                        "Please request a quotation for the property again."
                    )
                    delivery_status = await deliver_text_dm(
                        customer_id, ai_reply, planned_actions
                    )
                    reply_status = "missing_site_visit_context"
                else:
                    try:
                        visit_date = parse_site_visit_date(message_text)
                        property_id = int(selected_property.get("id"))
                        available_slots = await run_in_threadpool(
                            site_visit_service.get_available_slots,
                            property_id,
                            visit_date
                        )

                        if not available_slots:
                            ai_reply = (
                                f"Sorry, there are no available site-visit slots on "
                                f"{visit_date.strftime('%d-%m-%Y')}. "
                                "Please enter another date in DD-MM-YYYY format."
                            )
                            delivery_status = await deliver_text_dm(
                                customer_id, ai_reply, planned_actions
                            )
                            reply_status = "no_site_visit_slots_available"
                        else:
                            quick_replies = []
                            for item in available_slots:
                                slot = item["slot"]
                                slot_title = slot.strftime("%I:%M %p").lstrip("0")
                                quick_replies.append({
                                    "title": slot_title,
                                    "payload": f"SFVISIT|SLOT|{slot.strftime('%Y-%m-%dT%H:%M')}"
                                })

                            quick_replies.append({
                                "title": "Enter manually",
                                "payload": "SFVISIT|MANUAL"
                            })

                            context["site_visit_date"] = visit_date.isoformat()
                            await run_in_threadpool(
                                conversation_flow_service.set_context,
                                customer_id,
                                context,
                                STATE_SITE_VISIT_SLOT
                            )

                            ai_reply = (
                                f"Available site-visit times for {visit_date.strftime('%d-%m-%Y')} "
                                f"at {selected_property.get('name', 'your selected property')}. "
                                "Please select a time below, or enter a date and time manually."
                            )
                            delivery_status = await deliver_quick_reply_menu(
                                customer_id,
                                ai_reply,
                                quick_replies,
                                planned_actions
                            )
                            reply_status = "site_visit_slots_displayed"

                    except (ValueError, TypeError) as error:
                        ai_reply = str(error)
                        delivery_status = await deliver_text_dm(
                            customer_id, ai_reply, planned_actions
                        )
                        reply_status = "invalid_site_visit_date"

            elif current_state == STATE_SITE_VISIT_SLOT:
                ai_reply = (
                    "Please choose one of the available time buttons above, "
                    "or tap Enter manually to type your preferred date and time."
                )
                delivery_status = await deliver_text_dm(
                    customer_id, ai_reply, planned_actions
                )
                reply_status = "awaiting_site_visit_slot_selection"

            elif current_state == STATE_SITE_VISIT_DATETIME:
                context = await run_in_threadpool(
                    conversation_flow_service.get_context,
                    customer_id
                )

                selected_property = (
                    context.get("selected_property")
                    if context else None
                )

                if (
                    not context
                    or not context.get("quotation_requested")
                    or not context.get("site_visit_requested")
                    or not selected_property
                ):
                    delivery_status = await deliver_text_dm(
                        customer_id,
                        "Your site-visit request session could not be found. "
                        "Please request a quotation for the property again.",
                        planned_actions
                    )

                    ai_reply = (
                        "Your site-visit request session could not be found."
                    )
                    reply_status = "missing_site_visit_context"

                else:
                    try:
                        preferred_visit_at = parse_site_visit_datetime(
                            message_text
                        )
                    except ValueError as error:
                        ai_reply = str(error)

                        if "DD-MM-YYYY HH:MM" in ai_reply:
                            ai_reply += " Example: 28-11-2026 10:30"

                        delivery_status = await deliver_text_dm(
                            customer_id,
                            ai_reply,
                            planned_actions
                        )
                        reply_status = "invalid_site_visit_datetime"

                    else:
                        try:
                            property_id = int(selected_property.get("id"))

                            booking = await run_in_threadpool(
                                site_visit_service.create_booking,
                                customer_id,
                                property_id,
                                preferred_visit_at.astimezone(timezone.utc)
                            )

                            context["site_visit_booking_id"] = booking["id"]
                            context["site_visit_booking_status"] = (
                                booking["booking_status"]
                            )
                            context["site_visit_preferred_at"] = (
                                preferred_visit_at.isoformat()
                            )

                            await run_in_threadpool(
                                conversation_flow_service.set_context,
                                customer_id,
                                context,
                                STATE_COMPLETED
                            )

                            display_visit_time = preferred_visit_at.strftime(
                                "%d-%m-%Y %I:%M %p"
                            )

                            if booking.get("duplicate"):
                                ai_reply = (
                                    f"Your site-visit request for "
                                    f"{selected_property.get('name', 'this property')} "
                                    f"on {display_visit_time} is already recorded. "
                                    "Our team will contact you to confirm the visit."
                                )
                                reply_status = (
                                    "site_visit_request_already_recorded"
                                )
                            else:
                                ai_reply = (
                                    f"Thank you! Your site-visit request for "
                                    f"{selected_property.get('name', 'this property')} "
                                    f"on {display_visit_time} has been recorded. "
                                    "Our team will contact you to confirm the visit. "
                                    "This is a request, not a confirmed appointment."
                                )
                                reply_status = "site_visit_request_recorded"

                            ai_reply = append_property_broker_details(
                                ai_reply,
                                booking
                            )

                            delivery_status = await deliver_text_dm(
                                customer_id,
                                ai_reply,
                                planned_actions
                            )

                        except ValueError as error:
                            ai_reply = str(error)
                            delivery_status = await deliver_text_dm(
                                customer_id,
                                ai_reply,
                                planned_actions
                            )
                            reply_status = "site_visit_booking_validation_failed"

            # ------------------------------------------
            # REQUIREMENTS COMPLETED
            # ------------------------------------------

            elif current_state == STATE_COMPLETED:
                context = await run_in_threadpool(
                    conversation_flow_service.get_context,
                    customer_id,
                )

                if (
                    context
                    and context.get("property_filters")
                    and context.get("matched_properties")
                ):
                    (
                        handled,
                        delivery_status,
                        ai_reply,
                        reply_status,
                    ) = await process_natural_property_message(
                        customer_id,
                        message_text,
                        history,
                        planned_actions,
                        context=context,
                    )
                else:
                    handled = False

                if not handled:
                    delivery_status = await deliver_quick_reply_menu(
                        customer_id,
                        "Your requirements have been saved. "
                        "What would you like to do next?",
                        [
                            {
                                "title": "See options",
                                "payload": "SFNEXT|OPTIONS"
                            },
                            {
                                "title": "Request quote",
                                "payload": "SFNEXT|QUOTE"
                            },
                            {
                                "title": "Start over",
                                "payload": "SFNEXT|RESTART"
                            }
                        ],
                        planned_actions
                    )

                    ai_reply = "Your requirements are saved."
                    reply_status = "requirements_already_completed"

            # ------------------------------------------
            # AI FALLBACK
            # ------------------------------------------

            else:
                ai_reply = await run_in_threadpool(
                    ai_reply_service.generate_reply,
                    message_text,
                    history,
                    customer_id
                )

                ai_reply = make_one_line_reply(ai_reply)

                delivery_status = await deliver_text_dm(
                    customer_id,
                    ai_reply,
                    planned_actions
                )

                reply_status = (
                    "generated_with_memory_and_lead_context"
                )

            # ------------------------------------------
            # CONVERSATION MEMORY
            # ------------------------------------------

            conversation_memory.add_message(
                customer_id,
                "user",
                message_text
            )

            conversation_memory.add_message(
                customer_id,
                "assistant",
                ai_reply
            )

            dm_results.append({
                **message,
                "reply_status": reply_status,
                "conversation_history_messages": len(
                    conversation_memory.get_history(customer_id)
                ),
                "ai_reply": ai_reply,
                "delivery_status": delivery_status
            })

            event_store.mark_processed(message_id)

        except Exception as error:
            dm_results.append({
                **message,
                "reply_status": "processing_failed",
                "error": str(error)
            })

    # --------------------------------------------------
    # 4. WEBHOOK RESPONSE
    # --------------------------------------------------

    return {
        "status": "received",
        "message": "Instagram webhook event processed",
        "object": data.get("object"),
        "processing": processing_result,
        "dm_processing": {
            "total_messages": len(dm_messages),
            "results": dm_results
        },
        "postback_processing": {
            "total_postbacks": len(postbacks),
            "results": postback_results
        },
        "planned_actions": planned_actions,
        "dm_auto_reply_enabled": DM_AUTO_REPLY_ENABLED
    }
