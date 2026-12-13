import type { Player, Squad } from "./types";

export function teamBudget(squads: Squad[], teamId: string, budget: number) {
  const rows = squads.filter((q) => q.team_id === teamId);
  const spent = rows.reduce((a, q) => a + Number(q.auction_price), 0);
  return { players: rows.length, spent, remaining: budget - spent, budget, pct: budget ? Math.min(100, (100 * spent) / budget) : 0, over: spent > budget };
}

export const unallocatedPool = (players: Player[], squads: Squad[], sessionId: string, onlyActive = true) => {
  const taken = new Set(squads.filter((q) => q.session_id === sessionId).map((q) => q.player_id));
  return players.filter((p) => !taken.has(p.id) && (p.is_active !== false || !onlyActive));
};

export function validateAllocation(squads: Squad[], sessionId: string, playerId: string, teamId: string, price: number, budget: number, editingId?: string): string[] {
  if (!Number.isInteger(price) || price < 0) return ["Auction price must be a non-negative whole number."];
  const errors: string[] = [];
  if (squads.some((q) => q.session_id === sessionId && q.player_id === playerId && q.id !== editingId)) errors.push("This player is already in a squad for this session.");
  const other = squads.filter((q) => q.team_id === teamId && q.id !== editingId).reduce((a, q) => a + Number(q.auction_price), 0);
  if (other + price > budget) errors.push(`Over budget: ${other + price} of ${budget} credits would be spent (${budget - other} remaining).`);
  return errors;
}
