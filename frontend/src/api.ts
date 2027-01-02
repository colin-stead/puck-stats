export interface PlayerListItem {
  id: number;
  nhl_id: number;
  name: string;
  team: string;
  position: string;
  position_category: 'Center' | 'Wing' | 'Defenseman';
  ranking: number;
  position_rank: number;
  previous_ranking: number | null;
  iq_score: number;
  consecutive_weeks: number;
  games: number;
  goals: number;
  assists: number;
  points: number;
  plus_minus: number;
  headshot_url: string;
}

export interface PlayerDetail extends PlayerListItem {
  number: number;
  primary_assists: number;
  time_on_ice_per_game: number;
  points_per_60: number;
  primary_assists_per_60: number;
  plus_minus_per_60: number;
  corsi_percentage: number;
  xgoals_percentage: number;
  description: string; // empty until generated; see fetchPlayerDescription
  updated_at: string;
  videos: { youtube_url: string; title: string; display_order: number }[];
  // Season-total gains since the start of this week; null for a new entrant.
  weekly: { goals: number; assists: number; points: number; plus_minus: number } | null;
  iq_breakdown: IqBreakdownPart[]; // effects add up to iq_score
  toi_bonus_threshold: number; // minutes per game
  highest_iq: { name: string; iq_score: number }; // best score among ranked players
}

export interface IqBreakdownPart {
  stat:
    | 'corsi_percentage'
    | 'xgoals_percentage'
    | 'points_per_60'
    | 'primary_assists_per_60'
    | 'plus_minus_per_60'
    | 'penalty_minutes_per_60'
    | 'xgoals_against_per_60'
    | 'time_on_ice_per_game';
  value: number;
  weight: number | null; // null for the ice-time bonus, which isn't a simple weight
  effect: number;
}

export type PositionFilter = 'All' | 'Center' | 'Wing' | 'Defenseman';

export async function fetchPlayers(position?: PositionFilter): Promise<PlayerListItem[]> {
  const params = new URLSearchParams();
  if (position && position !== 'All') params.set('position', position);
  const query = params.toString();
  const res = await fetch(`/api/players${query ? `?${query}` : ''}`);
  if (!res.ok) throw new Error(`Failed to fetch players: ${res.status}`);
  return res.json();
}

export async function fetchPlayer(nhlId: number): Promise<PlayerDetail> {
  const res = await fetch(`/api/players/${nhlId}`);
  if (!res.ok) throw new Error(`Failed to fetch player ${nhlId}: ${res.status}`);
  return res.json();
}

// Slow (several seconds) on the first view after a weekly refresh, while the text is generated.
// Resolves to '' if generation failed.
export async function fetchPlayerDescription(nhlId: number): Promise<string> {
  const res = await fetch(`/api/players/${nhlId}/description`);
  if (!res.ok) throw new Error(`Failed to fetch description for ${nhlId}: ${res.status}`);
  return (await res.json()).description;
}
