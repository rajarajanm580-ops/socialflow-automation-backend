
from app.services.property_matching import (
    property_matching_service,
)


class RealEstateService:

    SUPPORTED_DISTRICTS = (
        "Salem",
        "Namakkal",
        "Coimbatore",
        "Trichy",
    )

    def _normalize_districts(self, districts):

        if districts is None:
            return None

        if isinstance(districts, str):
            districts = [districts]

        if not isinstance(districts, (list, tuple, set)):
            return []

        normalized = []

        for district in districts:

            if not isinstance(district, str):
                continue

            district = district.strip().title()

            if district in self.SUPPORTED_DISTRICTS:
                if district not in normalized:
                    normalized.append(district)

        return normalized

    def find_properties_for_customer(self, requirements):

        requirements = requirements or {}

        districts = self._normalize_districts(
            requirements.get("districts")
        )

        # Reject invalid multi-district selections.
        if districts is not None and not districts:
            return []

        # Search only within the four supported districts.
        # Multiple selected districts are supported.
        matches = property_matching_service.find_matching_properties(
            property_type=requirements.get("property_type"),
            location=requirements.get("preferred_location"),
            district=requirements.get("district"),
            districts=districts,
            flexible_location=requirements.get(
                "flexible_location", False
            ),
            min_budget=requirements.get("min_budget"),
            max_budget=requirements.get("max_budget"),
            min_area=requirements.get("min_area"),
            max_area=requirements.get("max_area"),
            bhk=requirements.get("bhk"),
        )

        return matches

    def format_property_message(self, properties):

        if not properties:
            return (
                "I couldn't find an available property matching "
                "your requirements in our current inventory.\n\n"
                "We currently serve Salem, Namakkal, Coimbatore "
                "and Trichy only.\n\n"
                "You can choose one of these districts or select "
                "Flexible location to explore inventory across "
                "all four districts."
            )

        message = (
            "Here are the available properties matching "
            "your requirements:\n\n"
        )

        for index, prop in enumerate(properties, start=1):

            total_price = prop.get("total_price")
            rate_per_sqft = prop.get("rate_per_sqft")
            area = prop.get("area_sqft")

            district = prop.get("district") or "Not specified"

            locality = (
                prop.get("area_locality")
                or prop.get("location")
                or "Not specified"
            )

            message += (
                f"{index}. {prop['property_name']}\n"
                f"Project: {prop['project_name']}\n"
                f"District: {district}\n"
                f"Location: {locality}\n"
            )

            if area is not None:
                message += f"Area: {area:,.0f} sq.ft.\n"
            else:
                message += "Area: Please confirm with our team\n"

            if total_price is not None:
                message += (
                    f"Total property price: ₹{total_price:,.2f}\n"
                )
            else:
                message += (
                    "Total property price: Please confirm with our team\n"
                )

            if rate_per_sqft is not None:
                message += (
                    f"Rate per sq.ft.: ₹{rate_per_sqft:,.2f}\n"
                )
            else:
                message += (
                    "Rate per sq.ft.: Not available in our records\n"
                )

            if prop.get("match_type") == "ALTERNATIVE":
                message += (
                    "Match: Alternative option "
                    "(some requirements differ)\n"
                )

            message += "\n"

        message += (
            "These prices are based on our property inventory.\n"
            "Registration, taxes and other charges are separate "
            "and must be confirmed by our team.\n\n"
            "Please select a property to continue."
        )

        return message


real_estate_service = RealEstateService()
