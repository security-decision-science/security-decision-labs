import { RiskScenario } from '../App.tsx';
import { DollarSign, TrendingUp } from 'lucide-react';
import { useState } from 'react';

interface SLEFGateProps {
  scenario: RiskScenario;
  /** Mean loss per loss event, from the engine */
  lmMean?: number;
  /** Each loss form's share of mean annual loss, from the engine */
  aleByForm?: Record<string, number> | null;
  showAnimation?: boolean;
}

const SECONDARY_FORMS = ['fines', 'competitive_advantage', 'reputation'];

export function SLEFGate({ scenario, lmMean, aleByForm }: SLEFGateProps) {
  const slefPct = scenario.slef;
  // Sums of the P50 inputs (what the analyst entered), not simulated values
  const primaryLoss = scenario.productivity + scenario.response + scenario.replacement;
  const secondaryLoss = scenario.fines + scenario.competitiveAdvantage + scenario.reputation;

  // Per-event split from the engine: the forms' shares of mean annual loss apply per event too
  const total = aleByForm ? Object.values(aleByForm).reduce((a, b) => a + b, 0) : 0;
  const secondaryShare = total > 0
    ? SECONDARY_FORMS.reduce((sum, k) => sum + (aleByForm?.[k] ?? 0), 0) / total
    : null;
  const simulated = lmMean !== undefined && secondaryShare !== null;
  const primaryPerEvent = simulated ? lmMean * (1 - secondaryShare) : 0;
  const secondaryPerEvent = simulated ? lmMean * secondaryShare : 0;

  const [showHelp, setShowHelp] = useState(false);

  return (
    <div className="bg-slate-50 rounded-xl p-6">
      <div className="grid grid-cols-2 gap-8">
        {/* Primary Loss */}
        <div className="border-2 rounded-lg p-4" style={{ backgroundColor: '#0EABA906', borderColor: '#0EABA930' }}>
          <div className="flex items-center gap-2 mb-3">
            <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: '#0EABA9' }}>
              <DollarSign className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="text-xs" style={{ color: '#0EABA9' }}>Primary Loss</div>
              <div className="text-sm text-slate-900">Direct, first-party loss</div>
              <div className="text-xs" style={{ color: '#0C9997' }}>(evaluated every event; may be $0) · P50 inputs</div>
            </div>
          </div>

          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-600">Productivity</span>
              <span className="text-slate-900 font-mono">${(scenario.productivity / 1000).toFixed(0)}K</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600">Response</span>
              <span className="text-slate-900 font-mono">${(scenario.response / 1000).toFixed(0)}K</span>
            </div>
            <div className="text-xs text-slate-500 -mt-1 mb-1">
              <span className="opacity-75">May be primary or secondary depending on what drives the spend (internal IR vs. litigation)</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600">Replacement</span>
              <span className="text-slate-900 font-mono">${(scenario.replacement / 1000).toFixed(0)}K</span>
            </div>
            <div className="pt-2 border-t flex justify-between" style={{ borderColor: '#0EABA930' }}>
              <span style={{ color: '#0C9997' }}>Sum of P50 inputs</span>
              <span className="font-mono" style={{ color: '#0C9997' }}>${(primaryLoss / 1000).toFixed(0)}K</span>
            </div>
          </div>
        </div>

        {/* Secondary Loss */}
        <div className="border-2 rounded-lg p-4 relative" style={{ backgroundColor: '#5944C606', borderColor: '#5944C630' }}>
          <div className="flex items-center gap-2 mb-3">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center transition-all`}
              style={{ backgroundColor: slefPct > 50 ? '#5944C6' : '#5944C680' }}
            >
              <TrendingUp className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="text-xs" style={{ color: '#5944C6' }}>Secondary Loss</div>
              <div className="flex items-center gap-2">
                <div className="text-sm" style={{ color: '#4835B0' }}>
                  Sometimes occurs ({slefPct.toFixed(0)}%) · P50 inputs
                </div>
                <button 
                  onClick={() => setShowHelp(!showHelp)}
                  className="text-xs underline"
                  style={{ color: '#5944C6' }}
                >
                  Why {slefPct.toFixed(0)}%?
                </button>
              </div>
            </div>
          </div>

          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-600">Fines & Judgments</span>
              <span className="text-slate-900 font-mono">${(scenario.fines / 1000).toFixed(0)}K</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600">Competitive Advantage</span>
              <span className="text-slate-900 font-mono">${(scenario.competitiveAdvantage / 1000).toFixed(0)}K</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600">Reputation</span>
              <span className="text-slate-900 font-mono">${(scenario.reputation / 1000).toFixed(0)}K</span>
            </div>
            <div className="pt-2 border-t space-y-1" style={{ borderColor: '#5944C630' }}>
              <div className="flex justify-between" style={{ color: '#5944C6' }}>
                <span>Sum of P50 inputs (if it occurs)</span>
                <span className="font-mono">${(secondaryLoss / 1000).toFixed(0)}K</span>
              </div>
              <div className="flex justify-between" style={{ color: '#4835B0' }}>
                <span>Mean per loss event, simulated</span>
                <span className="font-mono">{simulated ? `$${(secondaryPerEvent / 1000).toFixed(0)}K` : '—'}</span>
              </div>
            </div>
          </div>

          {/* Gate visualization */}
          <div className="absolute -left-3 top-1/2 -translate-y-1/2 w-6 h-24 rounded-l-lg flex items-center justify-center"
            style={{ backgroundColor: '#5944C680' }}
          >
            <div className="text-xs transform -rotate-90 whitespace-nowrap" style={{ color: '#4835B0' }}>
              {slefPct.toFixed(0)}% gate
            </div>
          </div>
        </div>
      </div>

      {/* Visual representation */}
      <div className="mt-6 pt-6 border-t border-slate-200">
        <div className="text-xs text-slate-500 mb-3">Mean Loss Magnitude per Event (simulated)</div>
        {simulated ? (
          <>
            <div className="flex items-center gap-0">
              <div 
                className="h-8 rounded-l-lg flex items-center justify-center text-xs px-3"
                style={{ 
                  width: `${(1 - secondaryShare) * 100}%`,
                  background: 'linear-gradient(to right, #0EABA980, #0EABA9B3)',
                  color: '#0F766E'
                }}
              >
                Primary ${(primaryPerEvent / 1000).toFixed(0)}K
              </div>
              <div 
                className="h-8 rounded-r-lg flex items-center justify-center text-xs px-3"
                style={{ 
                  width: `${secondaryShare * 100}%`,
                  background: 'linear-gradient(to right, #5944C680, #5944C6B3)',
                  color: '#5B21B6'
                }}
              >
                Secondary ${(secondaryPerEvent / 1000).toFixed(0)}K
              </div>
            </div>
            <div className="text-right mt-2 text-sm text-slate-600">
              Mean LM = ${(lmMean / 1000).toFixed(0)}K
            </div>
          </>
        ) : (
          <div className="text-sm text-slate-500">Waiting for simulation results…</div>
        )}
      </div>
    </div>
  );
}