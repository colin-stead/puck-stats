import type { PlayerListItem } from '@/api';

/** Places moved in the overall ranking since last week. Renders nothing for a new entrant. */
export function RankDelta({ player }: { player: PlayerListItem }) {
  if (player.previous_ranking == null) return null;
  const delta = player.previous_ranking - player.ranking;
  const color = delta > 0 ? 'text-green-700' : delta < 0 ? 'text-red-600' : 'text-gray-500';
  const label = delta > 0 ? `up ${delta}` : delta < 0 ? `down ${-delta}` : 'no change';
  return (
    <span role="img" aria-label={label} className={`text-xs font-semibold whitespace-nowrap ${color}`}>
      {delta > 0 ? `▲${delta}` : delta < 0 ? `▼${-delta}` : '—'}
    </span>
  );
}
