import moneyPuckLogo from '@/assets/moneypuck-logo.png';

export function DataAttribution() {
  return (
    <a
      href="https://moneypuck.com"
      target="_blank"
      rel="noopener noreferrer"
      className="mt-6 flex w-fit items-center gap-3 ml-auto text-sm text-gray-500 hover:text-gray-900 transition-colors"
    >
      <span>
        Stats from <span className="font-semibold">MoneyPuck.com</span>
      </span>
      {/* The logo file has a white background; multiply hides it on gray pages. */}
      <img src={moneyPuckLogo} alt="" width={160} height={151} className="h-14 w-auto mix-blend-multiply" />
    </a>
  );
}
