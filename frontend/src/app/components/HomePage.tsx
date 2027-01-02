import { useState, useEffect } from 'react';
import { useLocation } from 'react-router';
import { PlayerTable } from './PlayerTable';
import { VideoSection } from './VideoSection';
import { AlgorithmDescription } from './AlgorithmDescription';
import { DataAttribution } from './DataAttribution';
import { Logo } from './Logo';
import { PositionFilter } from './PositionFilter';
import { fetchPlayers, type PositionFilter as PositionFilterType } from '@/api';

export function HomePage() {
  const [positionFilter, setPositionFilter] = useState<PositionFilterType>('All');
  const [topVideoPlayers, setTopVideoPlayers] = useState<{ name: string; youtubeUrl?: string }[]>([]);
  const [tableLoaded, setTableLoaded] = useState(false);
  const { hash, key } = useLocation();
  // A season is named after the year it starts in, and starts in October (month 9).
  const today = new Date();
  const seasonStartYear = today.getFullYear() - (today.getMonth() < 9 ? 1 : 0);
  const nextYearShort = String(seasonStartYear + 1).slice(-2);
  const seasonLabel = `${seasonStartYear}-${nextYearShort}`;

  useEffect(() => {
    fetchPlayers('All')
      .then((players) =>
        setTopVideoPlayers(
          players.slice(0, 3).map((p) => ({ name: p.name }))
        )
      )
      .catch(() => {});
  }, []);

  // Footer links use hashes, which the router doesn't scroll to. Wait for the table, since its
  // rows push the sections below it down. The key re-runs this when the same link is clicked again.
  useEffect(() => {
    if (hash && tableLoaded) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash, key, tableLoaded]);

  return (
    <div className="min-h-screen bg-gradient-to-b from-gray-50 to-white">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-12">
        <header className="text-center mb-12">
          <Logo className="text-3xl mb-6" />
          <h1 className="text-5xl font-bold mb-4 bg-gradient-to-r from-blue-600 to-purple-600 bg-clip-text text-transparent">
            Top 10 NHL Skaters By IQ
          </h1>
          <p className="text-xl text-gray-600">
            The definitive ranking of hockey's elite performers
          </p>
        </header>

        <AlgorithmDescription />

        <div id="rankings" className="scroll-mt-6 lg:bg-white lg:rounded-xl lg:shadow-xl lg:p-8 mb-8">
          <h2 className="text-3xl font-bold mb-4 lg:mb-6">{seasonLabel} Rankings</h2>
          <PositionFilter
            selectedPosition={positionFilter}
            onPositionChange={setPositionFilter}
          />
          <PlayerTable positionFilter={positionFilter} onLoaded={() => setTableLoaded(true)} />
          <DataAttribution />
        </div>

        <VideoSection players={topVideoPlayers} />
      </div>
    </div>
  );
}
