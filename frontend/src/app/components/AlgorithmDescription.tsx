const FACTORS = [
  { label: 'Points / 60', weight: '+20%' },
  { label: 'Corsi%', weight: '+20%' },
  { label: 'Primary assists / 60', weight: '+15%' },
  { label: 'Expected goals %', weight: '+15%' },
  { label: 'Plus/minus / 60', weight: '+10%' },
  { label: 'Elite ice time', weight: '+2 bonus' },
  { label: 'Penalty minutes / 60', weight: '−15%' },
  { label: 'Expected goals against / 60', weight: '−10%' },
];

export function AlgorithmDescription() {
  return (
    <section id="how-it-works" className="mt-12 pt-8 border-t border-gray-200 text-sm text-gray-600">
      <h2 className="text-lg font-semibold text-gray-900 mb-2">How Hockey IQ works</h2>
      <p className="max-w-3xl mb-4">
        One number for offense, playmaking, chance quality, and two-way play. Each stat is multiplied by its
        weight and added up. Penalties count against you, because smart players stay out of the box.
      </p>
      <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-8 mb-4">
        {FACTORS.map(({ label, weight }) => (
          <div key={label} className="flex justify-between gap-4 py-1.5 border-b border-gray-100">
            <dt>{label}</dt>
            <dd className={`font-semibold whitespace-nowrap ${weight.startsWith('−') ? 'text-red-600' : 'text-gray-900'}`}>
              {weight}
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-gray-500">
        Skaters need 10+ minutes a game and, once the season is underway, 10+ games played. The ice-time bonus starts
        at 21 minutes a game for forwards and 23 for defensemen, plus 0.1 for each extra minute.
      </p>
    </section>
  );
}
