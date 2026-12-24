"""The trip domain: state shape, fake travel data and the agent-side tools.

Nothing here knows about AG-UI. Tools are plain functions that take validated
arguments, change the state dict in place and return a JSON-friendly result.
agent.py turns those changes into protocol events.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, Field

EMPTY_STATE: dict[str, Any] = {
    "destination": None,
    "budget": 600,
    "days": [],  # [{"items": [{"id", "time", "title", "cost", "by"}]}]
    "hotel": None,  # {"name", "price"} (price is per night)
    "booking": None,  # {"ref", "total", "traveller"}
}

ACTIVITIES = {
    "lisbon": [
        ("Tram 28 and Alfama walk", 4), ("Fado dinner in Mouraria", 45),
        ("Belém Tower and pastéis", 18), ("Sunset sail on the Tagus", 55),
        ("Tile workshop", 40), ("LX Factory and food market", 25),
        ("Sintra palaces day trip", 60), ("Miradouro picnic", 12),
    ],
    "kyoto": [
        ("Fushimi Inari at dawn", 0), ("Kaiseki tasting menu", 90),
        ("Arashiyama bamboo grove", 5), ("Tea ceremony in Gion", 35),
        ("Nishiki Market lunch crawl", 25), ("Pottery class", 45),
        ("Philosopher's Path walk", 0), ("Riverside izakaya night", 40),
    ],
    "istanbul": [
        ("Hagia Sophia and Sultanahmet", 25), ("Bosphorus ferry at sunset", 6),
        ("Grand Bazaar with a guide", 20), ("Meyhane dinner in Beyoğlu", 40),
        ("Kadıköy street food tour", 35), ("Historic hammam", 60),
        ("Balat colour walk", 0), ("Galata Tower and coffee", 30),
    ],
}
GENERIC_ACTIVITIES = [
    ("Old town walking tour", 15), ("Local dinner spot", 40),
    ("City museum", 14), ("Rooftop evening", 25),
    ("Food market lunch", 18), ("Day trip by train", 45),
    ("Riverside walk", 0), ("Cooking class", 55),
]
HOTELS = [
    {"name": "The Lantern Hostel", "price": 38, "blurb": "Private room, shared kitchen"},
    {"name": "Casa Verde Guesthouse", "price": 82, "blurb": "Quiet street, breakfast included"},
    {"name": "Grand Meridian", "price": 165, "blurb": "Rooftop pool, central"},
]


class ToolError(Exception):
    """A tool refused. The message goes back to the model as the tool result."""


# ------------------------------------------------------------------ helpers


def nights(state: dict) -> int:
    return max(len(state["days"]) - 1, 1)


def total_cost(state: dict) -> float:
    activities = sum(i["cost"] for d in state["days"] for i in d["items"])
    hotel = state["hotel"]["price"] * nights(state) if state["hotel"] else 0
    return activities + hotel


def _require_open(state: dict) -> None:
    if state["booking"]:
        raise ToolError("This trip is already booked and can no longer change.")


# -------------------------------------------------------------------- tools


class SetTrip(BaseModel):
    """Set the destination and trip length. Items the user added are kept."""

    destination: str = Field(min_length=1, max_length=60)
    days: int = Field(ge=1, le=5)


def set_trip(state: dict, a: SetTrip) -> Any:
    _require_open(state)
    old = state["days"]
    state["destination"] = a.destination
    state["hotel"] = None
    state["days"] = [
        {"items": [i for i in old[n]["items"] if i["by"] == "you"] if n < len(old) else []}
        for n in range(a.days)
    ]
    kept = [i["title"] for d in state["days"] for i in d["items"]]
    return {"ok": True, "keptUserItems": kept}


class SearchPlaces(BaseModel):
    """Search activities or hotels in a city. Prices are in EUR."""

    city: str
    kind: Literal["activities", "hotels"]


def search_places(state: dict, a: SearchPlaces) -> Any:
    if a.kind == "hotels":
        return HOTELS
    found = ACTIVITIES.get(a.city.strip().lower(), GENERIC_ACTIVITIES)
    return [{"title": t, "cost": c} for t, c in found]


class AddActivity(BaseModel):
    """Add one activity to a day of the itinerary."""

    day: int = Field(ge=1, description="1-based day number")
    time: str = Field(pattern=r"^\d{2}:\d{2}$", description="24h HH:MM")
    title: str = Field(min_length=1, max_length=120)
    cost: float = Field(ge=0)


def add_activity(state: dict, a: AddActivity) -> Any:
    _require_open(state)
    if a.day > len(state["days"]):
        raise ToolError(f"The trip has only {len(state['days'])} days.")
    items = state["days"][a.day - 1]["items"]
    item = {
        "id": uuid.uuid4().hex[:8], "time": a.time, "title": a.title,
        "cost": a.cost, "by": "agent",
    }
    items.append(item)
    items.sort(key=lambda i: i["time"])
    return {"ok": True, "id": item["id"]}


class RemoveActivity(BaseModel):
    """Remove one activity by id."""

    id: str


def remove_activity(state: dict, a: RemoveActivity) -> Any:
    _require_open(state)
    for day in state["days"]:
        for item in day["items"]:
            if item["id"] == a.id:
                day["items"].remove(item)
                return {"ok": True, "removed": item["title"]}
    raise ToolError(f"No activity with id {a.id}.")


class BookTrip(BaseModel):
    """Book the whole trip and charge the user. The user must approve first."""

    traveller: str = Field(min_length=1, max_length=80)
    requests: str = Field(default="", max_length=300, description="Special requests")


def check_bookable(state: dict) -> None:
    _require_open(state)
    if not state["destination"] or not state["hotel"]:
        raise ToolError("Set a destination and let the user choose a hotel first.")


def book_trip(state: dict, a: BookTrip) -> Any:
    check_bookable(state)
    state["booking"] = {
        "ref": "TRIP-" + uuid.uuid4().hex[:5].upper(),
        "total": total_cost(state),
        "traveller": a.traveller,
    }
    return {"ok": True, **state["booking"], "requests": a.requests}


TOOLS: dict[str, tuple[type[BaseModel], Callable[[dict, Any], Any]]] = {
    "set_trip": (SetTrip, set_trip),
    "search_places": (SearchPlaces, search_places),
    "add_activity": (AddActivity, add_activity),
    "remove_activity": (RemoveActivity, remove_activity),
    "book_trip": (BookTrip, book_trip),
}
NEEDS_APPROVAL = {"book_trip"}


def tool_specs() -> list[dict]:
    """The agent-side tools in OpenAI function format."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": model.__doc__,
                "parameters": model.model_json_schema(),
            },
        }
        for name, (model, _) in TOOLS.items()
    ]
