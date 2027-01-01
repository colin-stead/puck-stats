interface LogoProps {
  /** Sets the size through font-size; the Q scales with the text. */
  className?: string;
  onDark?: boolean;
}

export function Logo({ className = '', onDark = false }: LogoProps) {
  const blue = onDark ? 'text-blue-400' : 'text-blue-600';
  const purple = onDark ? 'text-purple-400' : 'text-purple-600';
  return (
    <span
      role="img"
      aria-label="TopShelfIQ"
      className={`inline-block whitespace-nowrap font-bold leading-none tracking-tight ${onDark ? 'text-white' : 'text-gray-900'} ${className}`}
    >
      TopShelf<span className={blue}>I</span>
      {/* The Q: a ring as tall as the capitals, with a hockey stick for a tail that dips below the baseline. */}
      <svg
        viewBox="0 0 44 40"
        fill="none"
        className="inline"
        style={{ height: '0.86em', width: '0.946em', verticalAlign: '-0.13em', marginLeft: '0.04em' }}
      >
        <circle cx="17" cy="17" r="14" stroke="currentColor" strokeWidth="6" className={blue} />
        <path
          d="M18 19 L31 37 H41"
          stroke="currentColor"
          strokeWidth="5"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={purple}
        />
      </svg>
    </span>
  );
}
