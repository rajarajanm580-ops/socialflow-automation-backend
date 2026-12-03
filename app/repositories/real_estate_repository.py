
from typing import Optional

from sqlalchemy import or_
from sqlmodel import Session, select

from app.database.connection import engine
from app.models.real_estate import (
    RealEstateProject,
    PropertyInventory,
)


# Business rule: SocialFlow serves only these four districts.
SUPPORTED_DISTRICTS = (
    "Salem",
    "Namakkal",
    "Coimbatore",
    "Trichy",
)


class RealEstateRepository:

    def get_session(self):
        if engine is None:
            raise RuntimeError("DATABASE_URL is not configured.")

        return Session(engine)

    def _apply_supported_districts(self, statement):
        """Never return projects outside the four supported districts."""
        return statement.where(
            RealEstateProject.district.in_(SUPPORTED_DISTRICTS)
        )

    def get_all_projects(self):
        with self.get_session() as session:
            statement = select(RealEstateProject).where(
                RealEstateProject.status == "ACTIVE"
            )

            statement = self._apply_supported_districts(statement)

            return session.exec(statement).all()

    def get_project_by_type(self, project_type: str):
        with self.get_session() as session:
            statement = select(RealEstateProject).where(
                RealEstateProject.project_type == project_type,
                RealEstateProject.status == "ACTIVE",
            )

            statement = self._apply_supported_districts(statement)

            return session.exec(statement).all()

    def get_properties_by_project(self, project_id: int):
        with self.get_session() as session:
            statement = (
                select(PropertyInventory)
                .join(
                    RealEstateProject,
                    PropertyInventory.project_id == RealEstateProject.id,
                )
                .where(
                    PropertyInventory.project_id == project_id,
                    PropertyInventory.availability_status == "AVAILABLE",
                    RealEstateProject.status == "ACTIVE",
                    RealEstateProject.district.in_(SUPPORTED_DISTRICTS),
                )
            )

            return session.exec(statement).all()

    def get_property_by_id(self, property_id: int):
        with self.get_session() as session:
            statement = (
                select(PropertyInventory)
                .join(
                    RealEstateProject,
                    PropertyInventory.project_id == RealEstateProject.id,
                )
                .where(
                    PropertyInventory.id == property_id,
                    PropertyInventory.availability_status == "AVAILABLE",
                    RealEstateProject.status == "ACTIVE",
                    RealEstateProject.district.in_(SUPPORTED_DISTRICTS),
                )
            )

            return session.exec(statement).first()

    def search_properties(
        self,
        property_type: Optional[str] = None,
        min_budget: Optional[float] = None,
        max_budget: Optional[float] = None,
        min_area: Optional[float] = None,
        max_area: Optional[float] = None,
        bhk: Optional[int] = None,
        location: Optional[str] = None,
        district: Optional[str] = None,
        districts: Optional[list[str]] = None,
    ):
        with self.get_session() as session:

            statement = (
                select(PropertyInventory, RealEstateProject)
                .join(
                    RealEstateProject,
                    PropertyInventory.project_id == RealEstateProject.id,
                )
                .where(
                    PropertyInventory.availability_status == "AVAILABLE",
                    RealEstateProject.status == "ACTIVE",
                    RealEstateProject.district.in_(SUPPORTED_DISTRICTS),
                )
            )

            # Property type filter.
            if property_type:
                statement = statement.where(
                    PropertyInventory.property_type == property_type
                )

            # Budget is compared against TOTAL property price.
            if min_budget is not None:
                statement = statement.where(
                    PropertyInventory.price >= min_budget
                )

            if max_budget is not None:
                statement = statement.where(
                    PropertyInventory.price <= max_budget
                )

            # Property area filter.
            if min_area is not None:
                statement = statement.where(
                    PropertyInventory.area_sqft >= min_area
                )

            if max_area is not None:
                statement = statement.where(
                    PropertyInventory.area_sqft <= max_area
                )

            # BHK filter.
            if bhk is not None:
                statement = statement.where(
                    PropertyInventory.bhk == bhk
                )

            # Multiple selected districts.
            if districts is not None:
                if not isinstance(districts, (list, tuple, set)):
                    return []

                normalized_districts = []

                for item in districts:
                    if not isinstance(item, str):
                        return []

                    normalized = item.strip().title()

                    if normalized not in SUPPORTED_DISTRICTS:
                        return []

                    if normalized not in normalized_districts:
                        normalized_districts.append(normalized)

                if not normalized_districts:
                    return []

                statement = statement.where(
                    RealEstateProject.district.in_(normalized_districts)
                )

            # Existing single-district filter.
            elif district:
                normalized_district = district.strip().title()

                if normalized_district not in SUPPORTED_DISTRICTS:
                    return []

                statement = statement.where(
                    RealEstateProject.district == normalized_district
                )

            # Location can be a district name or a locality.
            if location:
                normalized_location = location.strip()
                normalized_district = normalized_location.title()

                if normalized_district in SUPPORTED_DISTRICTS:
                    statement = statement.where(
                        RealEstateProject.district == normalized_district
                    )
                else:
                    statement = statement.where(
                        or_(
                            RealEstateProject.location.ilike(
                                f"%{normalized_location}%"
                            ),
                            RealEstateProject.area_locality.ilike(
                                f"%{normalized_location}%"
                            ),
                        )
                    )

            return session.exec(statement).all()


real_estate_repository = RealEstateRepository()
