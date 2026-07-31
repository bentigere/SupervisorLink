"""Presentation-layer view models, built from sqlite3.Row objects returned by
db.py. These exist so templates can use attribute access (staff.name,
area.description, idea.area.name, ...) the same way they would with an ORM,
without needing an ORM."""

from dataclasses import dataclass, field
from typing import List, Optional

import db as db_module


@dataclass
class AreaView:
    id: int
    staff_id: int
    name: str
    description: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            id=row["id"],
            staff_id=row["staff_id"],
            name=row["name"],
            description=row["description"],
        )


@dataclass
class IdeaView:
    id: int
    staff_id: int
    area_id: Optional[int]
    title: str
    description: str
    area: Optional[AreaView] = None

    @classmethod
    def from_row(cls, row, area=None):
        return cls(
            id=row["id"],
            staff_id=row["staff_id"],
            area_id=row["area_id"],
            title=row["title"],
            description=row["description"],
            area=area,
        )


@dataclass
class UserView:
    id: int
    email: str
    name: str
    title: Optional[str]
    bio: Optional[str]
    password_hash: str
    is_authenticated: bool = True
    areas: List[AreaView] = field(default_factory=list)
    ideas: List[IdeaView] = field(default_factory=list)

    @property
    def display_name(self):
        return f"{self.title} {self.name}".strip() if self.title else self.name

    @classmethod
    def from_row(cls, row, conn=None, load_relations=False):
        user = cls(
            id=row["id"],
            email=row["email"],
            name=row["name"],
            title=row["title"],
            bio=row["bio"],
            password_hash=row["password_hash"],
        )
        if load_relations and conn is not None:
            areas = [AreaView.from_row(r) for r in db_module.get_areas_for_staff(conn, user.id)]
            area_by_id = {a.id: a for a in areas}
            ideas = [
                IdeaView.from_row(r, area=area_by_id.get(r["area_id"]))
                for r in db_module.get_ideas_for_staff(conn, user.id)
            ]
            user.areas = areas
            user.ideas = ideas
        return user


class AnonymousUser:
    is_authenticated = False
    id = None
    display_name = ""


