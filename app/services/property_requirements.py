
class PropertyRequirementsMapper:

    SUPPORTED_DISTRICTS = (
        "Salem",
        "Namakkal",
        "Coimbatore",
        "Trichy",
    )

    PROPERTY_TYPES = {
        1: "RESIDENTIAL_PLOT",
        2: "APARTMENT",
        3: "VILLA",
        4: "INDIVIDUAL_HOUSE",
        5: "COMMERCIAL_PROPERTY",
    }

    PLOT_BUDGET_RANGES = {
        "Below ₹25 lakh": (0, 2_500_000),
        "₹25–50 lakh": (2_500_000, 5_000_000),
        "₹50 lakh–₹1 crore": (5_000_000, 10_000_000),
        "₹1–2 crore": (10_000_000, 20_000_000),
        "Above ₹2 crore": (20_000_000, None),
    }

    GENERAL_BUDGET_RANGES = {
        "Below ₹50 lakh": (0, 5_000_000),
        "₹50 lakh–₹1 crore": (5_000_000, 10_000_000),
        "₹1–2 crore": (10_000_000, 20_000_000),
        "₹2–5 crore": (20_000_000, 50_000_000),
        "Above ₹5 crore": (50_000_000, None),
    }

    AREA_RANGES = {
        "Below 600 sq.ft": (None, 600),
        "600–1200 sq.ft": (600, 1200),
        "1200–2400 sq.ft": (1200, 2400),
        "Above 2400 sq.ft": (2400, None),

        "Below 1000 sq.ft": (None, 1000),
        "1000–2000 sq.ft": (1000, 2000),
        "2000–3000 sq.ft": (2000, 3000),
        "Above 3000 sq.ft": (3000, None),

        "1000–1500 sq.ft": (1000, 1500),
        "1500–2500 sq.ft": (1500, 2500),
        "2500–4000 sq.ft": (2500, 4000),
        "Above 4000 sq.ft": (4000, None),

        "Below 500 sq.ft": (None, 500),
        "500–1000 sq.ft": (500, 1000),
        "1000–2500 sq.ft": (1000, 2500),
        "2500–5000 sq.ft": (2500, 5000),
        "Above 5000 sq.ft": (5000, None),
    }

    GENERIC_LOCATIONS = {
        "other",
        "not sure",
        "within my city",
        "nearby areas",
        "specific location",
    }

    def _normalize(self, value):
        if not isinstance(value, str):
            return ""

        return " ".join(value.strip().split())

    def _identify_district(self, location):
        normalized = self._normalize(location).casefold()

        if not normalized:
            return None

        for district in self.SUPPORTED_DISTRICTS:
            if district.casefold() in normalized:
                return district

        return None

    def _parse_budget(self, budget, service_id):
        budget = self._normalize(budget)

        if not budget or budget.casefold() in {
            "not sure",
            "other",
        }:
            return None, None

        ranges = (
            self.PLOT_BUDGET_RANGES
            if service_id == 1
            else self.GENERAL_BUDGET_RANGES
        )

        return ranges.get(budget, (None, None))

    def _parse_area(self, value):
        if value is None or value == "":
            return None

        try:
            area = float(value)
            return area if area > 0 else None
        except (TypeError, ValueError):
            return None

    def _get_area_answer(self, service_id, answers):
        if service_id == 1:
            return answers.get("plot_size")

        if service_id == 3:
            return (
                answers.get("built_up_area")
                or answers.get("land_area")
            )

        if service_id == 4:
            return answers.get("land_area")

        if service_id == 5:
            return answers.get("area")

        return None

    def _get_bhk(self, service_id, answers):
        if service_id == 2:
            value = answers.get("bhk")
        elif service_id in (3, 4):
            value = answers.get("bedrooms")
        else:
            return None

        value = self._normalize(value).casefold()

        if not value or "not sure" in value:
            return None

        if value.startswith("5+"):
            return None

        digits = "".join(
            character
            for character in value
            if character.isdigit()
        )

        return int(digits) if digits else None

    def map_answers(self, service_id, answers):
        answers = answers or {}

        if service_id not in self.PROPERTY_TYPES:
            return None

        property_type = self.PROPERTY_TYPES[service_id]

        min_budget, max_budget = self._parse_budget(
            answers.get("budget"),
            service_id,
        )

        exact_area = self._parse_area(
            answers.get("exact_area_sqft")
            or answers.get("area_sqft")
        )

        area_answer = self._get_area_answer(
            service_id,
            answers,
        )

        min_area = None
        max_area = None

        if exact_area is not None:
            min_area = exact_area
            max_area = exact_area
        elif area_answer in self.AREA_RANGES:
            min_area, max_area = self.AREA_RANGES[area_answer]

        bhk = self._get_bhk(service_id, answers)

        location = self._normalize(
            answers.get("location")
            or answers.get("preferred_location")
        )

        flexible_location = (
            location.casefold() == "flexible location"
        )

        district = self._identify_district(
            answers.get("district")
            or answers.get("identified_district")
            or location
        )

        preferred_location = None
        location_status = "missing"

        if flexible_location:
            location_status = "flexible"

        elif district:
            preferred_location = district
            location_status = "supported_district"

        elif location and location.casefold() not in self.GENERIC_LOCATIONS:
            preferred_location = location
            location_status = "locality_lookup"

        elif location.casefold() in self.GENERIC_LOCATIONS:
            location_status = "needs_location_detail"

        return {
            "service_id": service_id,
            "property_type": property_type,
            "preferred_location": preferred_location,
            "district": district,
            "flexible_location": flexible_location,
            "location_status": location_status,
            "supported_districts": list(
                self.SUPPORTED_DISTRICTS
            ),
            "min_budget": min_budget,
            "max_budget": max_budget,
            "min_area": min_area,
            "max_area": max_area,
            "bhk": bhk,
        }

    def map_residential_plot_answers(self, answers):
        return self.map_answers(1, answers)


property_requirements_mapper = PropertyRequirementsMapper()
