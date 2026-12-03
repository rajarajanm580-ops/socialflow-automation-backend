
class BusinessKnowledge:

    BUSINESS_INFO = {
        "business_name": "Rajan's Real Estate Services",
        "business_type": "Real Estate",
        "location": "Tamil Nadu, India"
    }

    REAL_ESTATE_SERVICES = [
        "Residential plots",
        "Apartments",
        "Villas",
        "Individual houses",
        "Commercial properties"
    ]

    PROJECTS = []

    def get_business_info(self):
        return self.BUSINESS_INFO

    def get_projects(self):
        return self.PROJECTS

    def get_knowledge(self):
        return {
            "business": self.get_business_info(),
            "real_estate_services": self.REAL_ESTATE_SERVICES,
            "projects": self.get_projects()
        }


business_knowledge = BusinessKnowledge()
