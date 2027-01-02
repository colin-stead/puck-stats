import type { ReactNode } from 'react';
import type { IqBreakdownPart, PlayerDetail } from '@/api';
import { formatMinutes } from '@/format';

const LABELS: Record<IqBreakdownPart['stat'], string> = {
  corsi_percentage: 'Corsi%',
  xgoals_percentage: 'Expected goals %',
  points_per_60: 'Points / 60',
  primary_assists_per_60: 'Primary assists / 60',
  plus_minus_per_60: 'Plus/minus / 60',
  penalty_minutes_per_60: 'Penalty minutes / 60',
  xgoals_against_per_60: 'Expected goals against / 60',
  time_on_ice_per_game: 'Elite ice time',
};

// Biggest first. Corsi% and expected goals % make up most of every score.
const ORDER: IqBreakdownPart['stat'][] = [
  'corsi_percentage',
  'xgoals_percentage',
  'time_on_ice_per_game',
  'points_per_60',
  'plus_minus_per_60',
  'primary_assists_per_60',
  'xgoals_against_per_60',
  'penalty_minutes_per_60',
];

/** A running-total chart of how each stat builds the player's IQ score. */
export function IqBreakdown({ player }: { player: PlayerDetail }) {
  const { iq_score: score, highest_iq: highest } = player;
  const toPercent = (n: number) => `${(n / highest.iq_score) * 100}%`;

  // Negative effects go right after the two big stats. At the end, the running total could
  // pass the highest score, and its bar would overflow, before they brought it back down.
  const sortKey = ({ stat, effect }: IqBreakdownPart) => {
    const index = ORDER.indexOf(stat);
    return index >= 2 && effect >= 0 ? index + ORDER.length : index;
  };
  const parts = [...player.iq_breakdown].sort((a, b) => sortKey(a) - sortKey(b));

  let total = 0;
  const rows = parts.map((part) => {
    const start = total;
    total += part.effect;
    return { part, left: Math.min(start, total) };
  });

  return (
    <section className="bg-white rounded-xl shadow-lg p-8 mb-8 tabular-nums">
      <h2 className="text-2xl font-bold mb-2">IQ Score Breakdown - {player.name}</h2>
      <p className="text-gray-600 mb-6">
        Each bar starts where the last one ended. Blue adds to the score and red takes away.
      </p>

      <ul>
        {rows.map(({ part, left }) => (
          <li key={part.stat} className="py-2.5 border-b border-gray-100">
            <Row
              label={<span className="font-medium">{LABELS[part.stat]}</span>}
              detail={describe(part, player.toi_bonus_threshold)}
              bar={
                <div className="relative h-7 bg-gray-100 rounded">
                  {part.effect !== 0 && (
                    <div
                      className={`absolute inset-y-0 min-w-[3px] rounded-xs ${part.effect < 0 ? 'bg-red-600' : 'bg-blue-600'}`}
                      style={{ left: toPercent(left), width: toPercent(Math.abs(part.effect)) }}
                    />
                  )}
                </div>
              }
              value={<Effect effect={part.effect} />}
            />
          </li>
        ))}
      </ul>

      <div className="pt-5">
        <Row
          label={<span className="text-lg font-bold">IQ Score</span>}
          detail={score >= highest.iq_score ? 'Highest score in the rankings' : `Highest score: ${highest.name}`}
          bar={
            <div className="h-9 bg-gray-200 rounded overflow-hidden">
              <div
                className="h-full rounded bg-gradient-to-r from-blue-600 to-purple-600"
                style={{ width: toPercent(score) }}
              />
            </div>
          }
          value={
            <span className="whitespace-nowrap">
              <span className="text-3xl font-bold text-purple-600">{score.toFixed(2)}</span>
              <span className="font-medium text-gray-600"> / {highest.iq_score.toFixed(2)}</span>
            </span>
          }
        />
      </div>

      <p className="text-sm text-gray-600 mt-5">Effects are rounded, so they may not add up exactly.</p>
    </section>
  );
}

// Label, bar and value side by side; on small screens the bar drops below the other two.
function Row({ label, detail, bar, value }: { label: ReactNode; detail: string; bar: ReactNode; value: ReactNode }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] md:grid-cols-[280px_minmax(0,1fr)_152px] gap-x-6 gap-y-2 items-center">
      <div>
        {label}
        <p className="text-sm text-gray-600">{detail}</p>
      </div>
      <div aria-hidden="true" className="col-span-full row-start-2 md:col-auto md:row-auto">
        {bar}
      </div>
      <div className="text-right">{value}</div>
    </div>
  );
}

function Effect({ effect }: { effect: number }) {
  const size = Math.abs(effect).toFixed(2);
  if (effect === 0) return <span className="font-semibold text-gray-600">{size}</span>;
  return (
    <span className={`font-semibold ${effect < 0 ? 'text-red-700' : 'text-gray-900'}`}>
      {effect < 0 ? '−' : '+'}
      {size}
    </span>
  );
}

/** How the effect was worked out, e.g. "61.3% × 20%". */
function describe({ stat, value, weight, effect }: IqBreakdownPart, toiThreshold: number) {
  if (weight === null) {
    return effect > 0
      ? `${formatMinutes(value)} a game, 2 + 0.1 per minute over ${toiThreshold}`
      : `${formatMinutes(value)} a game, bonus starts at ${formatMinutes(toiThreshold)}`;
  }
  const shown = stat.endsWith('_percentage') ? `${value}%` : value.toFixed(2);
  const sign = stat === 'plus_minus_per_60' && value > 0 ? '+' : '';
  return `${sign}${shown.replace('-', '−')} × ${Math.round(Math.abs(weight) * 100)}%`;
}
