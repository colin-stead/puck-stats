import { Link } from 'react-router';
import type { PlayerListItem } from '@/api';
import { ImageWithFallback } from './figma/ImageWithFallback';
import { RankDelta } from './RankDelta';

interface PlayerCardGridProps {
  players: PlayerListItem[];
  isAll: boolean;
  className?: string;
}

/** The rankings as cards, for screens too narrow for the table. Shows the same data as a table row. */
export function PlayerCardGrid({ players, isAll, className = '' }: PlayerCardGridProps) {
  return (
    <ul className={`grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5 tabular-nums ${className}`}>
      {players.map((player) => (
        <li key={player.id} className="min-w-0">
          <PlayerCard player={player} isAll={isAll} />
        </li>
      ))}
    </ul>
  );
}

function PlayerCard({ player, isAll }: { player: PlayerListItem; isAll: boolean }) {
  const [firstName, ...rest] = player.name.split(' ');
  const lastName = rest.join(' ');

  return (
    <Link
      to={`/player/${player.nhl_id}`}
      state={{ player }}
      className="flex h-full flex-col overflow-hidden rounded-xl border border-gray-200 bg-white shadow-xs hover:shadow-md transition-shadow"
    >
      <div className="relative flex h-24 items-end justify-center bg-slate-100">
        <ImageWithFallback
          src={player.headshot_url || `https://cms.nhl.bamgrid.com/images/headshots/current/168x168/${player.nhl_id}.jpg`}
          alt=""
          className="h-[88px] w-[88px] object-cover"
        />
        {/* previous_ranking is an overall rank, so the delta always sits with the overall number. */}
        <div className="absolute left-3 top-2 flex flex-col">
          <span className="text-[26px] leading-[30px] font-bold">{isAll ? player.ranking : player.position_rank}</span>
          {isAll && <RankDelta player={player} />}
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-2 px-3 pt-2.5 pb-3">
        <div>
          <div className="flex flex-wrap justify-between gap-x-1.5 leading-4">
            <span className="text-[13px] text-gray-700">{firstName}</span>
            {player.consecutive_weeks > 0 && (
              <span className="text-xs leading-4 text-gray-600 whitespace-nowrap" title="Consecutive weeks in top 10">
                {player.consecutive_weeks}w streak
              </span>
            )}
          </div>
          <div className="text-[17px] leading-[22px] font-bold break-words">{lastName}</div>
          <div className="flex flex-wrap gap-x-1 text-xs leading-[18px] text-gray-600">
            <span>{player.team} ·</span>
            <span>{player.position} ·</span>
            <span className="whitespace-nowrap">
              {isAll ? (
                `#${player.position_rank} ${player.position_category[0]}`
              ) : (
                <>
                  #{player.ranking} ovr <RankDelta player={player} />
                </>
              )}
            </span>
          </div>
        </div>

        <div className="mt-auto flex items-baseline justify-between border-t border-gray-200 pt-2">
          <span className="text-xs text-gray-600">IQ</span>
          <span className="text-[22px] leading-[26px] font-bold text-purple-600">{player.iq_score.toFixed(2)}</span>
        </div>

        <dl className="-mx-1 grid grid-cols-[repeat(4,1fr)_1.4fr]">
          <Stat label="GP" value={player.games} className="font-medium" />
          <Stat label="G" value={player.goals} />
          <Stat label="A" value={player.assists} />
          <Stat label="P" value={player.points} className="font-bold text-blue-600" />
          <Stat
            label="+/-"
            value={`${player.plus_minus > 0 ? '+' : ''}${player.plus_minus}`}
            className={`font-semibold ${player.plus_minus >= 0 ? 'text-green-700' : 'text-red-600'}`}
          />
        </dl>
      </div>
    </Link>
  );
}

function Stat({ label, value, className = 'font-semibold' }: { label: string; value: number | string; className?: string }) {
  return (
    <div className="flex flex-col-reverse items-center">
      <dt className="text-[11px] leading-[14px] text-gray-600">{label}</dt>
      <dd className={`text-sm leading-5 ${className}`}>{value}</dd>
    </div>
  );
}
