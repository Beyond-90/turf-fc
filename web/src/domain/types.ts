export type MatchStatus = "scheduled" | "live" | "half_time" | "full_time" | "cancelled";
export type SessionStatus = "draft" | "upcoming" | "ongoing" | "completed" | "cancelled";

export interface Player {
  id: string; name: string; nickname?: string | null; preferred_position?: string | null; jersey_number?: number | null;
  profile_image_url?: string | null; is_active?: boolean; created_at?: string;
}
export interface Session {
  id: string; name: string; session_date: string; venue: string; start_time: string; booking_duration: number;
  tournament_format: string; number_of_teams: number; half_duration: number; halftime_duration: number; match_break_duration: number;
  buffer_duration: number; auction_budget: number; final_required: boolean; status: SessionStatus; created_at: string;
}
export interface Team {
  id: string; session_id: string; team_name: string; captain_name?: string | null; captain_is_playing?: boolean;
  primary_colour: string; secondary_colour: string; sort_order: number; tiebreak_rank?: number | null;
}
export interface Squad {
  id: string; session_id: string; team_id: string; player_id: string; auction_price: number;
  assigned_position?: string | null; is_captain?: boolean;
}
export interface Match {
  id: string; session_id: string; match_number: number; match_stage: "league" | "final";
  home_team_id: string | null; away_team_id: string | null; status: MatchStatus;
  home_score: number | null; away_score: number | null; home_penalty_score?: number | null; away_penalty_score?: number | null;
  scheduled_start?: string | null; scheduled_end?: string | null; actual_start?: string | null; second_half_start?: string | null; version: number;
}
export interface Stat {
  id?: string; match_id: string; player_id: string; team_id: string; goals: number; assists: number; yellow_cards: number; red_cards: number;
  clean_sheet?: boolean | null; is_goalkeeper?: boolean; appeared?: boolean; dismissed?: boolean;
}
export interface Result { session_id: string; champion_team_id: string; runner_up_team_id?: string | null; completed_at: string }
export interface AppSetting { key: string; value: unknown }

export interface Snapshot {
  players: Player[]; sessions: Session[]; teams: Team[]; squads: Squad[]; matches: Match[];
  player_match_stats: Stat[]; session_results: Result[]; app_settings: AppSetting[]; fetched_at: string;
}

export interface StandingRow {
  team_id: string; team_name: string; rank: number; P: number; W: number; D: number; L: number; GF: number; GA: number; GD: number; Pts: number;
  form: string[]; unresolved: boolean; decided_by: string;
}
