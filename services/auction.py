"""Auction / squad budget logic. Pure functions."""
from __future__ import annotations


def team_budget(squad_rows: list[dict], team_id: str, budget: int) -> dict:
    rows = [q for q in squad_rows if q["team_id"] == team_id]
    spent = sum(int(q["auction_price"]) for q in rows)
    return {"players": len(rows), "spent": spent, "remaining": budget - spent, "budget": budget,
            "pct": min(100.0, 100.0 * spent / budget) if budget else 0.0, "over": spent > budget}


def unallocated_pool(players: list[dict], squad_rows: list[dict], session_id: str, only_active: bool = True) -> list[dict]:
    taken = {q["player_id"] for q in squad_rows if q["session_id"] == session_id}
    return [p for p in players if p["id"] not in taken and (p.get("is_active", True) or not only_active)]


def validate_allocation(squad_rows: list[dict], session_id: str, player_id: str, team_id: str, price: int, budget: int,
                        editing_squad_id: str | None = None) -> list[str]:
    errors = []
    if price is None or int(price) != price or price < 0:
        errors.append("Auction price must be a non-negative whole number.")
        return errors
    for q in squad_rows:
        if q["session_id"] == session_id and q["player_id"] == player_id and q.get("id") != editing_squad_id:
            errors.append("This player is already in a squad for this session.")
            break
    spent_other = sum(int(q["auction_price"]) for q in squad_rows
                      if q["team_id"] == team_id and q.get("id") != editing_squad_id)
    if spent_other + price > budget:
        errors.append(f"Over budget: {spent_other + int(price)} of {budget} credits would be spent "
                      f"({budget - spent_other} remaining).")
    return errors
