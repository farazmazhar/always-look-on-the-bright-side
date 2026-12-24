"""The domain: a dinner party. Knows nothing about AG-UI, A2UI or LLMs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

EMPTY_STATE: dict = {"guests": 4, "menu": [], "order": None}

_COLUMNS = ("id", "name", "course", "diet", "minutes", "price")
RECIPES = [
    dict(zip(_COLUMNS, row))
    for row in [
        ("r1", "Tomato and burrata salad", "starter", "vegetarian", 10, 4.5),
        ("r2", "Roasted pumpkin soup", "starter", "vegan", 35, 2.5),
        ("r3", "Smoked salmon blinis", "starter", "any", 20, 6),
        ("r4", "Mushroom risotto", "main", "vegetarian", 40, 5),
        ("r5", "Chickpea and spinach curry", "main", "vegan", 30, 3.5),
        ("r6", "Lemon roast chicken", "main", "any", 80, 6.5),
        ("r7", "Baked sea bass", "main", "any", 35, 9),
        ("r8", "Dark chocolate mousse", "dessert", "vegetarian", 20, 3),
        ("r9", "Poached pears", "dessert", "vegan", 30, 2.5),
        ("r10", "Lemon tart", "dessert", "vegetarian", 50, 3.5),
    ]
]
_SUITS = {"any": {"any", "vegetarian", "vegan"}, "vegetarian": {"vegetarian", "vegan"}, "vegan": {"vegan"}}


class ToolError(Exception):
    """Something the model can read and correct."""


class FindRecipes(BaseModel):
    diet: Literal["any", "vegetarian", "vegan"] = "any"
    course: Literal["starter", "main", "dessert"] | None = None


class UpdateParty(BaseModel):
    guests: int | None = Field(None, ge=1, le=20)
    add: list[str] = Field(default_factory=list, description="recipe ids to put on the menu")
    remove: list[str] = Field(default_factory=list, description="recipe ids to take off the menu")


class OrderGroceries(BaseModel):
    pass


def total(state: dict) -> float:
    return round(sum(d["price"] for d in state["menu"]) * state["guests"], 2)


def find_recipes(state: dict, args: FindRecipes) -> Any:
    return [
        r for r in RECIPES
        if r["diet"] in _SUITS[args.diet] and args.course in (None, r["course"])
    ]


def update_party(state: dict, args: UpdateParty) -> Any:
    known = {r["id"]: r for r in RECIPES}
    if bad := [i for i in args.add if i not in known]:
        raise ToolError(f"Unknown recipe ids: {', '.join(bad)}. Use ids from find_recipes.")
    if state["order"]:
        raise ToolError("The groceries are already ordered, so the party can not change.")
    if args.guests is not None:
        state["guests"] = args.guests
    state["menu"] = [d for d in state["menu"] if d["id"] not in args.remove]
    have = {d["id"] for d in state["menu"]}
    state["menu"] += [known[i] for i in dict.fromkeys(args.add) if i not in have]
    return {"ok": True, "guests": state["guests"], "menu": [d["name"] for d in state["menu"]],
            "total_eur": total(state)}


def check_orderable(state: dict) -> None:
    if state["order"]:
        raise ToolError("The groceries are already ordered.")
    if not state["menu"]:
        raise ToolError("The menu is empty. Add dishes first.")


def order_groceries(state: dict, args: OrderGroceries) -> Any:
    check_orderable(state)
    state["order"] = {"total": total(state)}
    return {"ok": True, "total_eur": state["order"]["total"]}


# name -> (argument model, function, description)
TOOLS = {
    "find_recipes": (FindRecipes, find_recipes, "Search the recipe book. Prices are EUR per guest."),
    "update_party": (UpdateParty, update_party, "Change the shared party: guest count and menu."),
    "order_groceries": (
        OrderGroceries, order_groceries,
        "Order the groceries for the current menu. Costs money: the app asks the user to approve.",
    ),
}
NEEDS_APPROVAL = {"order_groceries"}


def tool_specs() -> list[dict]:
    return [
        {"type": "function", "function": {
            "name": name, "description": text, "parameters": model.model_json_schema()}}
        for name, (model, _, text) in TOOLS.items()
    ]
