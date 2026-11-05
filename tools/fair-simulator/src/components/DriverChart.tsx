import { TrendingUp, Info } from 'lucide-react';
import { useState } from 'react';

interface DriverChartProps {
  /** Each loss form's share of mean annual loss, from the engine (sums to `ale`) */
  aleByForm: Record<string, number> | null;
  /** Mean annual loss from the engine */
  ale: number;
}

const FORMS: { key: string; name: string; type: 'primary' | 'secondary' }[] = [
  { key: 'productivity', name: 'Productivity Loss', type: 'primary' },
  { key: 'response', name: 'Response Costs', type: 'primary' },
  { key: 'replacement', name: 'Replacement Costs', type: 'primary' },
  { key: 'fines', name: 'Fines & Judgments', type: 'secondary' },
  { key: 'competitive_advantage', name: 'Competitive Advantage', type: 'secondary' },
  { key: 'reputation', name: 'Reputation Damage', type: 'secondary' },
];

export function DriverChart({ aleByForm, ale }: DriverChartProps) {
  const [showInfo, setShowInfo] = useState(false);

  const drivers = FORMS
    .map(f => ({ ...f, contribution: aleByForm?.[f.key] ?? 0 }))
    .filter(d => d.contribution > 0)
    .sort((a, b) => b.contribution - a.contribution);

  const maxContribution = Math.max(1, ...drivers.map(d => d.contribution));
  const sumOf = (type: 'primary' | 'secondary') =>
    drivers.filter(d => d.type === type).reduce((sum, d) => sum + d.contribution, 0);

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-6">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <TrendingUp className="w-5 h-5 text-slate-600" />
          <div>
            <h3 className="text-slate-900">What Drives the Risk?</h3>
            <p className="text-sm text-slate-500">Contribution to mean annual loss</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-2 py-1 bg-slate-100 text-slate-600 text-xs rounded">
            Method: simulated loss by form (expected-value decomposition)
          </span>
          <button
            onClick={() => setShowInfo(!showInfo)}
            className="p-1 hover:bg-slate-100 rounded"
            title="Show method details"
          >
            <Info className="w-4 h-4 text-slate-500" />
          </button>
        </div>
      </div>

      {showInfo && (
        <div className="mb-4 p-3 bg-slate-50 rounded-lg text-sm text-slate-600 border border-slate-200">
          <p className="mb-2">
            <strong>Method:</strong> each bar is the mean, over simulated years, of the loss that form
            caused that year (secondary forms only on loss events where the secondary loss event occurred).
            The bars add up to the mean annual loss.
          </p>
          <p>
            This splits the average. It does not say which input the result is most sensitive to
            (see Sensitivity Analysis), and a form with a heavy tail can matter more for bad years than its share suggests.
          </p>
        </div>
      )}

      {!aleByForm ? (
        <p className="text-sm text-slate-500">Waiting for simulation results…</p>
      ) : (
        <div className="space-y-4">
          {drivers.map((driver) => {
            const percentage = ale > 0 ? (driver.contribution / ale) * 100 : 0;
            const barWidth = (driver.contribution / maxContribution) * 100;

            return (
              <div key={driver.key}>
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm text-slate-700">{driver.name}</span>
                    <span
                      className="px-1.5 py-0.5 text-xs rounded text-white"
                      style={{ backgroundColor: driver.type === 'primary' ? '#0EABA9' : '#5944C6' }}
                    >
                      {driver.type === 'primary' ? 'Primary' : 'Secondary'}
                    </span>
                  </div>
                  <div className="text-sm text-slate-900 font-mono">
                    ${(driver.contribution / 1000).toFixed(0)}K ({percentage.toFixed(1)}%)
                  </div>
                </div>
                <div className="h-8 bg-slate-100 rounded-lg overflow-hidden">
                  <div
                    className="h-full flex items-center justify-end px-3 text-xs transition-all"
                    style={{
                      width: `${barWidth}%`,
                      background: driver.type === 'primary'
                        ? 'linear-gradient(to right, #0EABA980, #0EABA9B3)'
                        : 'linear-gradient(to right, #5944C680, #5944C6B3)',
                      color: driver.type === 'primary' ? '#0F766E' : '#5B21B6'
                    }}
                  >
                    {barWidth > 20 && `${percentage.toFixed(0)}%`}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {aleByForm && (
        <div className="mt-6 pt-4 border-t border-slate-200">
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <div className="text-slate-500 mb-1">Primary loss</div>
              <div className="text-slate-900">${(sumOf('primary') / 1000).toFixed(0)}K per year on average</div>
            </div>
            <div>
              <div className="text-slate-500 mb-1">Secondary loss</div>
              <div className="text-slate-900">${(sumOf('secondary') / 1000).toFixed(0)}K per year on average (only when it occurs)</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
