import { useLocation, useNavigate, useParams } from 'react-router';
import { ArrowLeft, Minus, Sparkles, TrendingDown, TrendingUp } from 'lucide-react';
import { useEffect, useLayoutEffect, useState } from 'react';
import {
  fetchPlayer,
  fetchPlayerDescription,
  type PlayerDetail as PlayerDetailType,
  type PlayerListItem,
} from '@/api';
import { DataAttribution } from './DataAttribution';
import { ImageWithFallback } from './figma/ImageWithFallback';
import { Skeleton } from './ui/skeleton';

export function PlayerDetail() {
  const nhlId = Number(useParams().playerId);
  const navigate = useNavigate();
  const location = useLocation();
  const [detail, setDetail] = useState<PlayerDetailType | null>(null);
  const [description, setDescription] = useState<string | null>(null); // null = still loading
  const [error, setError] = useState<string | null>(null);

  // The browser keeps the rankings page's scroll position on navigation, so start at the top.
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, [nhlId]);

  useEffect(() => {
    let cancelled = false;
    setDetail(null);
    setDescription(null);
    setError(null);

    fetchPlayer(nhlId)
      .then((data) => {
        if (cancelled) return;
        setDetail(data);
        if (data.description) {
          setDescription(data.description);
          return;
        }
        return fetchPlayerDescription(nhlId)
          .catch(() => '')
          .then((text) => {
            if (!cancelled) setDescription(text);
          });
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });

    return () => {
      cancelled = true;
    };
  }, [nhlId]);

  // The rankings table passes its row along, so the header can render before the fetch returns.
  const preview = (location.state as { player?: PlayerListItem } | null)?.player;
  const player: PlayerListItem | null = detail ?? (preview?.nhl_id === nhlId ? preview : null);

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <h2 className="text-2xl font-bold mb-4">Skater Not Found</h2>
          <button
            onClick={() => navigate('/')}
            className="px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
          >
            Back to Rankings
          </button>
        </div>
      </div>
    );
  }

  const rankDelta = player?.previous_ranking != null ? player.previous_ranking - player.ranking : null;

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-6xl mx-auto px-6 py-8">
        <button
          onClick={() => navigate('/')}
          className="flex items-center gap-2 text-blue-600 hover:text-blue-800 mb-6 transition-colors"
        >
          <ArrowLeft className="w-5 h-5" />
          Back to Rankings
        </button>

        {/* Header card */}
        <div className="bg-white rounded-xl shadow-lg p-8 mb-8">
          <div className="flex flex-col md:flex-row gap-8 items-start">
            {player ? (
              <ImageWithFallback
                key={player.nhl_id}
                src={player.headshot_url || `https://cms.nhl.bamgrid.com/images/headshots/current/168x168/${player.nhl_id}.jpg`}
                alt={player.name}
                className="w-48 h-48 rounded-lg object-cover shadow-md"
              />
            ) : (
              <Skeleton className="w-48 h-48 rounded-lg bg-gray-200" />
            )}
            <div className="flex-1 w-full">
              {player ? (
                <>
                  <div className="flex items-center gap-3 mb-2">
                    <span className="text-5xl font-bold text-gray-300">#{player.ranking}</span>
                    <h1 className="text-4xl font-bold">{player.name}</h1>
                    {rankDelta !== null && rankDelta !== 0 && (
                      <span className={`flex items-center gap-1 text-sm font-semibold px-2 py-1 rounded-full ${rankDelta > 0 ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                        {rankDelta > 0 ? <TrendingUp className="w-4 h-4" /> : <TrendingDown className="w-4 h-4" />}
                        {Math.abs(rankDelta)}
                      </span>
                    )}
                    {rankDelta === 0 && (
                      <span className="flex items-center gap-1 text-sm font-semibold px-2 py-1 rounded-full bg-gray-100 text-gray-500">
                        <Minus className="w-4 h-4" /> Same
                      </span>
                    )}
                  </div>
                  <p className="text-xl text-gray-600 mb-1">{player.team} · {player.position} · #{player.position_rank} {player.position_category === 'Wing' ? 'wing' : player.position_category.toLowerCase()}</p>
                  {player.consecutive_weeks > 0 && (
                    <p className="text-sm text-blue-600 font-medium mb-4">
                      {player.consecutive_weeks} consecutive week{player.consecutive_weeks !== 1 ? 's' : ''} in top 10
                    </p>
                  )}
                </>
              ) : (
                <>
                  <Skeleton className="h-10 w-72 max-w-full mb-4 bg-gray-200" />
                  <Skeleton className="h-6 w-48 mb-3 bg-gray-200" />
                  <Skeleton className="h-4 w-40 mb-4 bg-gray-200" />
                </>
              )}

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-4">
                <StatCard label="Points" value={player?.points} color="blue" />
                <StatCard label="Goals" value={player?.goals} color="green" />
                <StatCard label="Assists" value={player?.assists} color="purple" />
                <StatCard label="+/-" value={player && formatSigned(player.plus_minus)} color={(player?.plus_minus ?? 0) >= 0 ? 'green' : 'red'} />
              </div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 mb-8">
          {/* Season stats */}
          <div className="bg-white rounded-xl shadow-lg p-8">
            <h2 className="text-2xl font-bold mb-6">Season Statistics</h2>
            <div className="space-y-1">
              <StatRow label="IQ Score" value={player?.iq_score} />
              <StatRow label="Games Played" value={player?.games} />
              <StatRow label="Time on Ice / Game" value={detail && formatMinutes(detail.time_on_ice_per_game)} />
              <StatRow label="Corsi%" value={detail?.corsi_percentage} />
              <StatRow label="xGoals%" value={detail && `${detail.xgoals_percentage}%`} />
              <StatRow label="Primary Assist Per 60" value={detail?.primary_assists_per_60} />
              <StatRow label="Plus Minus Per 60" value={detail?.plus_minus_per_60} />
            </div>
          </div>

          {/* AI scouting report */}
          <div className={`bg-white rounded-xl shadow-lg p-8 flex flex-col ${description === null ? 'glass-sweep' : ''}`}>
            <h2 className="text-2xl font-bold mb-2">Skater Analysis</h2>
            <div role="status" className="flex-1 flex flex-col">
              {description === null ? (
                <div className="flex-1 min-h-48 flex flex-col items-center justify-center gap-3 text-gray-500">
                  <Sparkles className="w-7 h-7 text-blue-600" aria-hidden="true" />
                  {/* Until the stats arrive we don't know whether the text needs generating. */}
                  <p className="font-medium">{detail ? 'Generating player description…' : 'Loading analysis…'}</p>
                </div>
              ) : description && detail ? (
                <div className="animate-in fade-in duration-500 motion-reduce:animate-none">
                  <p className="text-xs text-gray-400 mb-4">
                    IQ {detail.iq_score} · {detail.consecutive_weeks}w streak · updated {new Date(detail.updated_at).toLocaleDateString()}
                  </p>
                  <div className="space-y-3">
                    {description.split(/\n\s*\n/).map((para, i) => (
                      <p key={i} className="text-gray-700 leading-relaxed">{para.trim()}</p>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-gray-400 italic">Analysis isn't available right now. Please check back later.</p>
              )}
            </div>
          </div>
        </div>

        {/* Advanced stats */}
        <div className="bg-white rounded-xl shadow-lg p-8 mb-8">
          <h2 className="text-2xl font-bold mb-6">Advanced Stats</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <AdvancedStatCard label="TopShelfIQ Score" value={player?.iq_score} subtitle="composite" />
            <AdvancedStatCard label="Corsi %" value={detail && `${detail.corsi_percentage}%`} subtitle="possession" />
            <AdvancedStatCard label="xGoals %" value={detail && `${detail.xgoals_percentage}%`} subtitle="shot quality" />
            <AdvancedStatCard label="Points / 60" value={detail?.points_per_60} subtitle="per 60 min" />
            <AdvancedStatCard label="Prim. Assists / 60" value={detail?.primary_assists_per_60} subtitle="per 60 min" />
            <AdvancedStatCard label="+/- per 60" value={detail?.plus_minus_per_60} subtitle="per 60 min" />
          </div>
        </div>

        {/* This week */}
        {detail?.weekly && (
          <div className="bg-white rounded-xl shadow-lg p-8 mb-8">
            <h2 className="text-2xl font-bold mb-6">This Week</h2>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <StatCard label="Points" value={detail.weekly.points} color="blue" />
              <StatCard label="Goals" value={detail.weekly.goals} color="green" />
              <StatCard label="Assists" value={detail.weekly.assists} color="purple" />
              <StatCard label="+/-" value={formatSigned(detail.weekly.plus_minus)} color={detail.weekly.plus_minus >= 0 ? 'green' : 'red'} />
            </div>
          </div>
        )}

        {/* Videos */}
        {detail && detail.videos.length > 0 && (
          <div className="bg-white rounded-xl shadow-lg p-8">
            <h2 className="text-2xl font-bold mb-6">Player Clips</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {detail.videos.map((video, index) => (
                <div key={video.youtube_url} className="flex flex-col justify-between gap-2">
                  {video.title && <h3 className="font-semibold text-gray-700">{video.title}</h3>}
                  <div className="relative w-full" style={{ paddingBottom: '56.25%' }}>
                    <iframe
                      className="absolute top-0 left-0 w-full h-full rounded-lg"
                      src={video.youtube_url}
                      loading="lazy"
                      title={video.title || `${detail.name} Video ${index + 1}`}
                      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                      allowFullScreen
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <DataAttribution />
      </div>
    </div>
  );
}

function formatSigned(n: number) {
  return n > 0 ? `+${n}` : n;
}

function formatMinutes(minutes: number) {
  const totalSecs = Math.round(minutes * 60);
  return `${Math.floor(totalSecs / 60)}:${String(totalSecs % 60).padStart(2, '0')}`;
}

// Stat components show a placeholder, sized to the text it replaces, while value is null/undefined.
type StatValue = string | number | null | undefined;

function StatCard({ label, value, color }: { label: string; value: StatValue; color: string }) {
  const colorMap: Record<string, string> = {
    blue: 'bg-blue-50 text-blue-600',
    green: 'bg-green-50 text-green-600',
    purple: 'bg-purple-50 text-purple-600',
    red: 'bg-red-50 text-red-600',
  };
  return (
    <div className={`${colorMap[color] ?? colorMap.blue} rounded-lg p-4`}>
      <p className="text-sm text-gray-600">{label}</p>
      {value == null ? <Skeleton className="h-8 w-14 my-0.5 bg-gray-200" /> : <p className="text-3xl font-bold">{value}</p>}
    </div>
  );
}

function StatRow({ label, value }: { label: string; value: StatValue }) {
  return (
    <div className="flex justify-between items-center py-2 border-b border-gray-100">
      <span className="text-gray-600">{label}</span>
      {value == null ? <Skeleton className="h-5 w-16 my-1 bg-gray-200" /> : <span className="font-semibold text-lg">{value}</span>}
    </div>
  );
}

function AdvancedStatCard({ label, value, subtitle }: { label: string; value: StatValue; subtitle: string }) {
  return (
    <div className="bg-gray-50 rounded-lg p-4 text-center">
      <p className="text-xs text-gray-500 mb-1">{subtitle}</p>
      {value == null ? <Skeleton className="h-8 w-16 mx-auto bg-gray-200" /> : <p className="text-2xl font-bold text-gray-800">{value}</p>}
      <p className="text-sm text-gray-600 mt-1">{label}</p>
    </div>
  );
}
