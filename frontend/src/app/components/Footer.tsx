import { Link } from 'react-router';
import { Logo } from './Logo';

const linkClass = 'hover:text-white transition-colors';

export function Footer() {
  return (
    <footer className="bg-slate-900 text-slate-300 text-sm">
      <div className="max-w-7xl mx-auto px-6 pt-12 pb-6">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-8">
          <div>
            <Logo onDark className="text-2xl mb-3" />
            <p>Ranking the NHL's smartest skaters.</p>
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white mb-3">Explore</h2>
            <ul className="space-y-2">
              <li><Link to="/#rankings" className={linkClass}>Rankings</Link></li>
              <li><Link to="/#how-it-works" className={linkClass}>How Hockey IQ works</Link></li>
            </ul>
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white mb-3">Data</h2>
            <ul className="space-y-2">
              <li>
                Stats from{' '}
                <a href="https://moneypuck.com" target="_blank" rel="noopener noreferrer" className={`underline underline-offset-2 ${linkClass}`}>
                  MoneyPuck.com
                </a>
              </li>
              <li>Updated every Monday</li>
            </ul>
          </div>
        </div>
        <p className="mt-10 pt-6 border-t border-slate-700 text-xs text-slate-400">
          Not affiliated with the NHL or MoneyPuck.
        </p>
      </div>
    </footer>
  );
}
