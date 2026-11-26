import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NCR = (
    "Delhi",
    "New Delhi",
    "Noida",
    "Greater Noida",
    "Gurugram",
    "Ghaziabad",
    "Faridabad",
)
INDIA_CITIES = (
    *NCR, "Bengaluru", "Hyderabad", "Pune", "Mumbai", "Chennai", "Kolkata",
    "Ahmedabad", "Chandigarh", "Jaipur", "Kochi", "Indore", "Coimbatore",
)
CITY_ALIASES = {
    "gurgaon": "Gurugram",
    "delhi ncr": "Delhi NCR",
    "ncr": "Delhi NCR",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "bangalore urban": "Bengaluru",
    "bengaluru urban": "Bengaluru",
    **{
        city.casefold(): city
        for city in INDIA_CITIES
    },
}
SKILL_ALIASES = {
    "golang": "go",
    "postgres": "postgresql",
    "nodejs": "node.js",
    "cplusplus": "c++",
    "csharp": "c#",
    "dotnet": ".net",
}
SKILL_TOKENS = {
    "c++": "skillcplusplus",
    "c#": "skillcsharp",
    ".net": "skilldotnet",
    "node.js": "skillnodejs",
}
ROLES = {
    "backend": (
        "backend",
        "back-end",
        "server-side",
        "api",
        "platform",
        "infrastructure",
    ),
    "frontend": ("frontend", "front-end", "react", "web ui"),
    "data": ("data science", "data engineer", "machine learning", "analytics"),
    "mobile": ("mobile", "android", "ios"),
    "security": ("security", "cybersecurity"),
    "fullstack": ("fullstack", "full stack", "full-stack"),
}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Location(Input):
    mode: Literal["office", "remote"]
    city: str | None = Field(default=None, min_length=1, max_length=80)
    country: str | None = Field(default=None, pattern=r"^(?:[A-Z]{2}|WORLD)$")

    @model_validator(mode="after")
    def check_shape(self):
        if self.mode == "office" and self.city and self.country is None:
            self.city = CITY_ALIASES.get(self.city.casefold(), self.city)
        elif self.mode != "remote" or self.country is None or self.city is not None:
            raise ValueError("Specify an office city or a remote country")
        return self


class MinimumPay(Input):
    amount: int = Field(gt=0, le=100_000_000)
    currency: Literal["INR", "USD", "EUR", "GBP"]
    period: Literal["month", "year", "hour", "week"]


def skill_id(value):
    normal = value.strip().casefold()
    if not re.fullmatch(r"[a-z0-9.+# -]{1,35}", normal) or not re.search(
        r"[a-z0-9]", normal
    ):
        raise ValueError("Invalid skill")
    return SKILL_ALIASES.get(normal, normal)


def role_family(value):
    lower = value.casefold()
    return next(
        (
            role
            for role, aliases in ROLES.items()
            if any(
                re.search(r"(?<![\w])" + re.escape(alias) + r"(?![\w])", lower)
                for alias in aliases
            )
        ),
        None,
    )


class Criteria(Input):
    query: str = Field(default="", max_length=200)
    role: (
        Literal[
            "backend", "frontend", "data", "mobile", "security", "fullstack", "other"
        ]
        | None
    ) = None
    career_stage: Literal["internship", "graduate", "junior", "all", "any"] = "internship"
    placement: Literal["accessible", "india_onsite", "india_remote", "worldwide", "relocation", "remote", "hybrid", "onsite"] | None = None
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    locations: list[Location] = Field(default_factory=list, max_length=20)
    pay_policy: Literal["any", "confirmed_paid", "min_amount", "unpaid"] = "any"
    minimum_pay: MinimumPay | None = None
    explicit_eligibility: bool = False
    required_skills: list[str] = Field(default_factory=list, max_length=20)
    preferred_skills: list[str] = Field(default_factory=list, max_length=20)

    def request_identity(self):
        fields = self.model_dump()
        # Keep the identity of existing typed turns and cursors when the filters are at their defaults.
        if self.career_stage == "internship":
            del fields["career_stage"]
        if self.placement is None:
            del fields["placement"]
        return fields

    @field_validator("required_skills", "preferred_skills")
    @classmethod
    def normalize_skills(cls, values):
        return list(dict.fromkeys(map(skill_id, values)))

    @model_validator(mode="after")
    def consistent(self):
        if self.explicit_eligibility and self.graduation_year is None:
            raise ValueError(
                "Which graduation year should employers explicitly accept?"
            )
        if self.pay_policy == "min_amount" and self.minimum_pay is None:
            raise ValueError("Minimum pay needs an amount, currency and period")
        if self.minimum_pay and self.pay_policy == "unpaid":
            raise ValueError("Should I keep the minimum pay or the unpaid requirement?")
        return self


class SearchRequest(Input):
    criteria: Criteria
    cursor: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=20, ge=1, le=50)
