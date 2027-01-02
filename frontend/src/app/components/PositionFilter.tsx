interface PositionFilterProps {
  selectedPosition: 'All' | 'Center' | 'Defenseman' | 'Wing';
  onPositionChange: (position: 'All' | 'Center' | 'Defenseman' | 'Wing') => void;
}

export function PositionFilter({ selectedPosition, onPositionChange }: PositionFilterProps) {
  const positions: Array<'All' | 'Center' | 'Defenseman' | 'Wing'> = ['All', 'Center', 'Wing', 'Defenseman'];

  return (
    <div className="flex flex-wrap gap-1.5 sm:gap-3 mb-4 lg:mb-6">
      {positions.map((position) => (
        <button
          key={position}
          onClick={() => onPositionChange(position)}
          className={`grow sm:grow-0 min-h-11 px-2 sm:px-6 sm:py-3 rounded-lg text-[13px] sm:text-base font-semibold whitespace-nowrap transition-all ${
            selectedPosition === position
              ? 'bg-blue-600 text-white sm:shadow-lg sm:scale-105'
              : 'bg-gray-200 lg:bg-gray-100 text-gray-700 hover:bg-gray-300 lg:hover:bg-gray-200'
          }`}
        >
          {position === 'All' ? 'All Skaters' : (position === 'Defenseman' ? 'Defensemen' : `${position}s`)}
        </button>
      ))}
    </div>
  );
}
