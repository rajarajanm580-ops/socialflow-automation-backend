
from app.repositories.real_estate_repository import (
    real_estate_repository,
    SUPPORTED_DISTRICTS,
)


class PropertyMatchingService:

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
                return []

            district = district.strip().title()

            if district not in SUPPORTED_DISTRICTS:
                return []

            if district not in normalized:
                normalized.append(district)

        return normalized

    def _format_property(self, property_obj, project, match_type):
        area = property_obj.area_sqft
        total_price = property_obj.price
        rate_per_sqft = property_obj.rate_per_sqft

        if (
            rate_per_sqft is None
            and area is not None
            and area > 0
            and total_price is not None
        ):
            rate_per_sqft = round(total_price / area, 2)

        property_photos = property_obj.photo_urls or []
        project_photos = project.photo_urls or []

        photo_urls = property_photos or project_photos

        return {
            "property_id": property_obj.id,
            "project_id": project.id,
            "project_name": project.project_name,
            "property_name": property_obj.property_name,
            "property_type": property_obj.property_type,
            "district": project.district,
            "location": project.location,
            "area_locality": project.area_locality,
            "area_sqft": area,
            "bhk": property_obj.bhk,
            "price": total_price,
            "total_price": total_price,
            "rate_per_sqft": rate_per_sqft,
            "availability": property_obj.availability_status,
            "description": property_obj.description,
            "photo_urls": photo_urls,
            "is_demo": project.is_demo,
            "match_type": match_type,
        }

    def find_matching_properties(
        self,
        property_type=None,
        location=None,
        min_budget=None,
        max_budget=None,
        min_area=None,
        max_area=None,
        bhk=None,
        district=None,
        flexible_location=False,
        districts=None,
    ):

        # Flexible location searches all four supported districts.
        if flexible_location:
            location = None
            district = None
            districts = None

        else:
            # Multiple district preferences take precedence
            # over the old single-district filter.
            if districts is not None:
                districts = self._normalize_districts(districts)

                if not districts:
                    return []

                district = None

            # Preserve existing single-district behavior.
            elif district:
                normalized_district = district.strip().title()

                if normalized_district not in SUPPORTED_DISTRICTS:
                    return []

                district = normalized_district

        # LEVEL 1: Exact match.
        exact_matches = real_estate_repository.search_properties(
            property_type=property_type,
            location=location,
            district=district,
            min_budget=min_budget,
            max_budget=max_budget,
            min_area=min_area,
            max_area=max_area,
            bhk=bhk,
            districts=districts,
        )

        if exact_matches:
            return [
                self._format_property(prop, project, "EXACT")
                for prop, project in exact_matches
            ]

        # LEVEL 2: Relax budget, area and BHK.
        # Keep the customer's selected district restrictions.
        alternatives = real_estate_repository.search_properties(
            property_type=property_type,
            location=location,
            district=district,
            districts=districts,
        )

        if alternatives:
            return [
                self._format_property(prop, project, "ALTERNATIVE")
                for prop, project in alternatives
            ]

        return []


property_matching_service = PropertyMatchingService()
