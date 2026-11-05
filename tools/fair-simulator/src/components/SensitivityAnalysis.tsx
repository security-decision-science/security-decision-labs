import { useState, useMemo, useEffect, useCallback } from 'react';
import { RiskScenario } from '../App.tsx';
import { X, Target, Info, Loader2 } from 'lucide-react';
import { ComposedChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Area } from 'recharts';
import { fairApi, type SensitivityCurvePoint, type TornadoResponse } from '@/utils/fairApi.ts';
import { scenarioToCalculationRequest, defaultedFactors } from '@/hooks/useFairCalculation.ts';

interface SensitivityAnalysisProps {
  scenario: RiskScenario;
  onClose: () => void;
}

type FAIRFactor = keyof Pick<RiskScenario,
  | 'threatEventFrequency'
  | 'susceptibility'
  | 'productivity'
  | 'response'
  | 'replacement'
  | 'fines'
  | 'competitiveAdvantage'
  | 'reputation'
  | 'slef'
>;
type MetricMode = 'mean' | 'p50' | 'p90';

// UI factor -> engine factor base name (see fair_risk_engine sensitivity_curve / tornado)
const ENGINE_FACTOR: Record<FAIRFactor, string> = {
  threatEventFrequency: 'tef',
  susceptibility: 'susc',
  slef: 'slef',
  productivity: 'productivity',
  response: 'response',
  replacement: 'replacement',
  fines: 'fines',
  competitiveAdvantage: 'competitive_adv',
  reputation: 'reputation',
};

const FACTOR_LABEL: Record<string, string> = {
  tef: 'TEF',
  contact_freq: 'Contact freq.',
  prob_action: 'Prob. of action',
  susc: 'Susceptibility',
  slef: 'SLEF',
  productivity: 'Productivity',
  response: 'Response',
  replacement: 'Replacement',
  fines: 'Fines',
  competitive_adv: 'Comp. Adv.',
  reputation: 'Reputation',
};

const RANGE_LABEL: Record<string, string> = {
  tef: 'TEF',
  susceptibility: 'Susceptibility',
  slef: 'SLEF',
  productivity: 'Productivity',
  response: 'Response',
  replacement: 'Replacement',
  fines: 'Fines',
  competitiveAdvantage: 'Comp. Adv.',
  reputation: 'Reputation',
};

// Elasticity and the partial derivative use the curve points at 100% ± this step
const DERIVATIVE_STEP = 10;
const CURVE_STEPS = 10;
const TORNADO_VARIATION = 20;

const fmtMoney = (v: number) => `$${Math.round(v).toLocaleString()}`;

export function SensitivityAnalysis({ scenario, onClose }: SensitivityAnalysisProps) {
  const [selectedFactor, setSelectedFactor] = useState<FAIRFactor>('threatEventFrequency');
  const [metricMode, setMetricMode] = useState<MetricMode>('mean');
  const [rangeMin, setRangeMin] = useState<number>(50);
  const [rangeMax, setRangeMax] = useState<number>(150);
  const [targetALE, setTargetALE] = useState<string>('');
  const [jointMode, setJointMode] = useState(false);
  const [coupledFactor, setCoupledFactor] = useState<FAIRFactor>('susceptibility');
  const [showTornado, setShowTornado] = useState(false);

  const [points, setPoints] = useState<SensitivityCurvePoint[]>([]);
  const [curveLoading, setCurveLoading] = useState(false);
  const [curveError, setCurveError] = useState<string | null>(null);
  const [tornado, setTornado] = useState<TornadoResponse | null>(null);
  const [tornadoLoading, setTornadoLoading] = useState(false);
  const [tornadoError, setTornadoError] = useState<string | null>(null);

  // Same request the main calculation sends, so the numbers agree
  const request = useMemo(() => scenarioToCalculationRequest(scenario), [scenario]);
  const defaulted = useMemo(() => defaultedFactors(scenario), [scenario]);

  // A decomposed TEF is contact frequency × probability of action: scaling contact frequency
  // by x scales TEF by x, while the TEF percentiles themselves are not used by the engine.
  const engineFactor = useCallback(
    (f: FAIRFactor) => (f === 'threatEventFrequency' && request.tef.decompose ? 'contact_freq' : ENGINE_FACTOR[f]),
    [request],
  );
  const engineFactors = useMemo(
    () => (jointMode && coupledFactor !== selectedFactor
      ? [engineFactor(selectedFactor), engineFactor(coupledFactor)]
      : [engineFactor(selectedFactor)]),
    [jointMode, coupledFactor, selectedFactor, engineFactor],
  );

  // Test points across the chosen range, always including 100% ± DERIVATIVE_STEP
  const scales = useMemo(() => {
    const lo = Math.max(0, Math.min(rangeMin, rangeMax));
    const hi = Math.max(rangeMin, rangeMax);
    const step = (hi - lo) / CURVE_STEPS;
    const values = Array.from({ length: CURVE_STEPS + 1 }, (_, i) => Math.round(lo + i * step));
    values.push(100 - DERIVATIVE_STEP, 100, 100 + DERIVATIVE_STEP);
    return Array.from(new Set(values)).sort((a, b) => a - b);
  }, [rangeMin, rangeMax]);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(async () => {
      setCurveLoading(true);
      setCurveError(null);
      try {
        const res = await fairApi.sensitivityCurve({ scenario: request, factors: engineFactors, scales });
        if (!cancelled) setPoints(res.points);
      } catch (e) {
        if (!cancelled) {
          setPoints([]);
          setCurveError(e instanceof Error ? e.message : 'Simulation engine unavailable');
        }
      } finally {
        if (!cancelled) setCurveLoading(false);
      }
    }, 400);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [request, engineFactors, scales]);

  useEffect(() => {
    if (!showTornado) return;
    let cancelled = false;
    (async () => {
      setTornadoLoading(true);
      setTornadoError(null);
      try {
        const res = await fairApi.sensitivityTornado(request, TORNADO_VARIATION);
        if (!cancelled) setTornado(res);
      } catch (e) {
        if (!cancelled) setTornadoError(e instanceof Error ? e.message : 'Simulation engine unavailable');
      } finally {
        if (!cancelled) setTornadoLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [showTornado, request]);

  const metricOf = (p: SensitivityCurvePoint) => p[metricMode] ?? 0;
  const validPoints = points.filter(p => !p.error && p.mean !== undefined);
  const failedPoints = points.filter(p => p.error);
  const at = (pct: number) => validPoints.find(p => p.scale_pct === pct);

  const data = validPoints.map(p => ({
    percentage: p.scale_pct.toFixed(0),
    aleMean: Math.round(p.mean ?? 0),
    aleP10: Math.round(p.p10 ?? 0),
    aleP50: Math.round(p.p50 ?? 0),
    aleP90: Math.round(p.p90 ?? 0),
  }));
  const getMetricValue = (d: (typeof data)[number]) =>
    metricMode === 'mean' ? d.aleMean : metricMode === 'p50' ? d.aleP50 : d.aleP90;

  // P50 of the selected factor as sent to the engine (the value a scale multiplies)
  const factorP50 = (() => {
    switch (selectedFactor) {
      case 'threatEventFrequency': return request.tef.percentiles.p50;
      case 'susceptibility': return request.susceptibility.percentiles.p50;
      case 'slef': return request.slef?.percentiles.p50 ?? 0;
      case 'productivity': return request.loss_forms.productivity?.p50 ?? 0;
      case 'response': return request.loss_forms.response?.p50 ?? 0;
      case 'replacement': return request.loss_forms.replacement?.p50 ?? 0;
      case 'fines': return request.loss_forms.fines?.p50 ?? 0;
      case 'competitiveAdvantage': return request.loss_forms.competitive_advantage?.p50 ?? 0;
      case 'reputation': return request.loss_forms.reputation?.p50 ?? 0;
    }
  })();

  // Central differences on the engine curve at 100% ± DERIVATIVE_STEP
  const derivative = (() => {
    const base = at(100);
    const lo = at(100 - DERIVATIVE_STEP);
    const hi = at(100 + DERIVATIVE_STEP);
    if (!base || !lo || !hi) return null;
    const m0 = metricOf(base);
    const dm = metricOf(hi) - metricOf(lo);
    const step = (2 * DERIVATIVE_STEP) / 100;
    return {
      elasticity: m0 > 0 ? (dm / m0) / step : null,
      slope: factorP50 > 0 ? dm / (step * factorP50) : null,
      baseline: m0,
    };
  })();

  // Smallest tested scale at which the metric falls to the target, by linear interpolation
  const solution = (() => {
    const target = parseFloat(targetALE);
    if (isNaN(target) || validPoints.length < 2) return null;
    for (let i = 0; i < validPoints.length - 1; i++) {
      const a = validPoints[i];
      const b = validPoints[i + 1];
      const ma = metricOf(a);
      const mb = metricOf(b);
      if ((ma - target) * (mb - target) <= 0 && ma !== mb) {
        const pct = a.scale_pct + ((target - ma) / (mb - ma)) * (b.scale_pct - a.scale_pct);
        return { percentage: pct, actualValue: factorP50 * (pct / 100), outside: false };
      }
    }
    return { percentage: NaN, actualValue: NaN, outside: true };
  })();

  const factors = [
    { id: 'threatEventFrequency', label: 'TEF', current: scenario.threatEventFrequency, unit: '' },
    { id: 'susceptibility', label: 'Susceptibility', current: scenario.susceptibility, unit: '%' },
    { id: 'slef', label: 'SLEF', current: scenario.slef, unit: '%' },
    { id: 'productivity', label: 'Productivity', current: scenario.productivity, unit: '$' },
    { id: 'response', label: 'Response', current: scenario.response, unit: '$' },
    { id: 'replacement', label: 'Replacement', current: scenario.replacement, unit: '$' },
    { id: 'fines', label: 'Fines', current: scenario.fines, unit: '$' },
    { id: 'competitiveAdvantage', label: 'Comp. Adv.', current: scenario.competitiveAdvantage, unit: '$' },
    { id: 'reputation', label: 'Reputation', current: scenario.reputation, unit: '$' },
  ];

  const selectedFactorData = factors.find(f => f.id === selectedFactor);
  const coupledLabel = factors.find(f => f.id === coupledFactor)?.label;
  const isSecondaryFactor = ['slef', 'fines', 'competitiveAdvantage', 'reputation'].includes(selectedFactor);
  const unitLabel = selectedFactorData?.unit === '$' ? '$1' : selectedFactorData?.unit === '%' ? '1 percentage point' : '1 event/year';
  const tornadoMax = Math.max(1, ...(tornado?.factors.map(f => f.swing ?? 0) ?? [1]));

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-[60] p-6">
      <div className="bg-white rounded-2xl max-w-7xl w-full max-h-[90vh] overflow-y-auto shadow-2xl">
        {/* Header */}
        <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-8 py-6 rounded-t-2xl">
          <div className="flex justify-between items-start mb-4">
            <div>
              <h2 className="text-2xl text-slate-900 mb-2">Sensitivity Analysis</h2>
              <p className="text-slate-600">{scenario.name}</p>
            </div>
            <button
              onClick={onClose}
              className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
            >
              <X className="w-5 h-5 text-slate-500" />
            </button>
          </div>

          <div className="flex items-center gap-4">
            <button
              onClick={() => setShowTornado(!showTornado)}
              className="px-4 py-2 text-sm bg-blue-50 text-blue-700 rounded-lg hover:bg-blue-100 transition-colors"
            >
              {showTornado ? 'Hide' : 'Show'} Drivers (tornado)
            </button>
            <div className="flex-1 text-xs text-slate-500">
              Method: simulation engine. The factor&apos;s whole distribution (P10, P50, P90) is scaled to each
              % of baseline, other factors fixed, same random seed at every point.
            </div>
          </div>
          <div className="mt-3 flex items-start gap-2 text-xs text-slate-500">
            <Info className="w-4 h-4 mt-0.5 text-slate-400" />
            <p>
              This view shows how sensitive the scenario&apos;s <span className="font-medium">annual loss</span> is
              to changes in a single FAIR factor. Every number comes from the same engine as the scenario&apos;s
              results. Steeper curves mean that factor matters more.
              {defaulted.length > 0 && (
                <span className="block mt-1">
                  Default P10/P90 spreads are used for: {defaulted.map(k => RANGE_LABEL[k]).join(', ')}
                  {' '}(no range entered).
                </span>
              )}
            </p>
          </div>
        </div>

        {/* Content */}
        <div className="p-8 space-y-8">
          {/* Tornado */}
          {showTornado && (
            <div className="bg-gradient-to-br from-blue-50 to-slate-50 rounded-xl p-6 border border-blue-200">
              <div className="flex items-center gap-2 mb-4">
                <h3 className="text-slate-900">Drivers of Annual Loss (one at a time)</h3>
              </div>
              {tornadoLoading && (
                <div className="flex items-center text-sm text-slate-500">
                  <Loader2 className="w-4 h-4 animate-spin mr-2" /> Running simulations…
                </div>
              )}
              {tornadoError && <p className="text-sm text-red-700">{tornadoError}</p>}
              {tornado && !tornadoLoading && (
                <div className="space-y-2">
                  {tornado.factors.map(f => (
                    <div key={f.factor} className="flex items-center gap-3">
                      <div className="w-32 text-sm text-slate-600">{FACTOR_LABEL[f.factor] ?? f.factor}</div>
                      {f.error ? (
                        <div className="flex-1 text-xs text-amber-700">{f.error}</div>
                      ) : (
                        <>
                          <div className="flex-1 bg-white rounded-full h-8 relative overflow-hidden border border-slate-200">
                            <div
                              className="bg-gradient-to-r from-slate-500 to-slate-600 h-full transition-all duration-500"
                              style={{ width: `${((f.swing ?? 0) / tornadoMax) * 100}%` }}
                            />
                          </div>
                          <div className="w-64 text-xs text-slate-600 text-right">
                            {fmtMoney(f.mean_low ?? 0)} → {fmtMoney(f.mean_high ?? 0)}
                          </div>
                        </>
                      )}
                    </div>
                  ))}
                </div>
              )}
              <p className="text-xs text-slate-500 mt-4">
                Each factor&apos;s distribution is scaled to −{TORNADO_VARIATION}% and +{TORNADO_VARIATION}% with the
                others fixed; the bar is the change in <span className="font-medium">mean</span> annual loss
                {tornado && <> (baseline {fmtMoney(tornado.baseline_mean)})</>}. This is a local, one-at-a-time ranking,
                not a variance decomposition: it ignores interactions and how uncertain each input is.
              </p>
            </div>
          )}

          {/* Factor Selection */}
          <div>
            <h3 className="text-sm text-slate-600 mb-4">Select FAIR Factor</h3>
            <div className="grid grid-cols-3 gap-3">
              {factors.map((factor) => (
                <button
                  key={factor.id}
                  onClick={() => setSelectedFactor(factor.id as FAIRFactor)}
                  className={`p-4 border rounded-lg transition-all text-left ${
                    selectedFactor === factor.id
                      ? 'border-slate-400 bg-slate-50 ring-2 ring-slate-300'
                      : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="text-xs text-slate-500 mb-2">{factor.label}</div>
                  <div className="text-lg text-slate-900">
                    {factor.unit === '$'
                      ? `$${(factor.current / 1000).toFixed(0)}K`
                      : factor.unit === '%'
                      ? `${factor.current}%`
                      : `${factor.current}`}
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Elasticity Chips */}
          <div className="bg-gradient-to-r from-slate-50 to-blue-50 rounded-xl p-6 border border-slate-200">
            <h3 className="text-sm text-slate-600 mb-4">Risk Elasticity & Sensitivity ({metricMode.toUpperCase()})</h3>
            <div className="grid grid-cols-2 gap-4">
              <div className="bg-white rounded-lg p-4 border border-slate-200">
                <div className="text-xs text-slate-500 mb-2">Risk Elasticity</div>
                <div className="text-2xl text-slate-900 mb-1">
                  {derivative?.elasticity != null ? `E = ${derivative.elasticity.toFixed(3)}` : 'E = n/a'}
                </div>
                <div className="text-xs text-slate-600">
                  {derivative && derivative.elasticity == null
                    ? `The ${metricMode.toUpperCase()} annual loss is 0 at baseline (loss events are expected less than once a year). Switch to Mean.`
                    : `ΔA/A ÷ Δx/x, from the engine at ${100 - DERIVATIVE_STEP}% and ${100 + DERIVATIVE_STEP}% of baseline`}
                </div>
              </div>
              <div className="bg-white rounded-lg p-4 border border-slate-200">
                <div className="text-xs text-slate-500 mb-2">Partial Derivative</div>
                <div className="text-sm text-slate-900 mb-1 font-mono">
                  Δ{metricMode.toUpperCase()} / Δ(P50 of {selectedFactorData?.label})
                </div>
                <div className="text-lg text-slate-700">
                  {derivative?.slope != null ? `≈ ${fmtMoney(derivative.slope)} per ${unitLabel}` : 'n/a'}
                </div>
              </div>
            </div>
            <p className="text-xs text-slate-500 mt-4 space-y-1">
              <span className="block">
                <span className="font-medium">Elasticity</span> tells you the % change in annual loss for a 1% change in this input (around the current value).
              </span>
              <span className="block">
                • If |E| &gt; 1 → annual loss moves more than proportionally (very sensitive).
              </span>
              <span className="block">
                • If |E| ≈ 1 → annual loss moves about one-for-one with the input.
              </span>
              <span className="block">
                • If |E| &lt; 1 → annual loss moves less than proportionally (less sensitive).
              </span>
              <span className="block">
                The <span className="font-medium">partial derivative</span> shows the absolute $ change in annual loss per unit of the factor&apos;s P50, with its whole distribution scaled.
                {jointMode && ` In coupled mode ${coupledLabel} moves too, so this is the combined effect.`}
              </span>
            </p>
          </div>

          {/* Secondary Gate Clarity */}
          {isSecondaryFactor && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-3">
              <div className="bg-amber-200 text-amber-900 text-xs px-2 py-1 rounded">SECONDARY</div>
              <div className="flex-1">
                <div className="text-sm text-amber-900">Secondary applies only when gate opens</div>
                <div className="text-xs text-amber-700 mt-1">
                  Secondary loss only shows up on loss events where the secondary loss event occurs
                  (probability SLEF, drawn per event by the engine). Its effect on annual loss is
                  therefore smaller than its size alone suggests.
                </div>
              </div>
            </div>
          )}

          {/* Target Solver */}
          <div className="bg-white rounded-xl border border-slate-200 p-6">
            <div className="flex items-center gap-2 mb-4">
              <Target className="w-5 h-5 text-slate-600" />
              <h3 className="text-slate-900">Solve for Target</h3>
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div className="col-span-2">
                <label className="block text-sm text-slate-600 mb-2">
                  Find {selectedFactorData?.label} needed for {metricMode.toUpperCase()} annual loss =
                </label>
                <input
                  type="number"
                  value={targetALE}
                  onChange={(e) => setTargetALE(e.target.value)}
                  placeholder="Enter target annual loss (e.g., 500000)"
                  className="w-full px-4 py-2 bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-400"
                />
              </div>
              {solution && (
                <div className={`rounded-lg p-4 border ${solution.outside ? 'bg-slate-50 border-slate-200' : 'bg-green-50 border-green-200'}`}>
                  {solution.outside ? (
                    <div className="text-xs text-slate-600">
                      Target not reached between {Math.min(rangeMin, rangeMax)}% and {Math.max(rangeMin, rangeMax)}% of baseline. Widen the test range.
                    </div>
                  ) : (
                    <>
                      <div className="text-xs text-green-700 mb-1">Required P50</div>
                      <div className="text-xl text-green-900">
                        {selectedFactorData?.unit === '$'
                          ? `$${(solution.actualValue / 1000).toFixed(0)}K`
                          : selectedFactorData?.unit === '%'
                          ? `${solution.actualValue.toFixed(1)}%`
                          : solution.actualValue.toFixed(2)}
                      </div>
                      <div className="text-xs text-green-700 mt-1">
                        {solution.percentage.toFixed(0)}% of baseline
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-4">
              Solves on the engine curve (linear interpolation between tested points) for the scale of the factor&apos;s
              distribution that gives the target. Uses the current test range{jointMode && ` and moves ${coupledLabel} too`}.
            </p>
          </div>

          {/* Joint Mode Toggle */}
          <div className="bg-slate-50 rounded-xl p-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-sm text-slate-600">Coupled Change (Joint Slider)</h3>
                <p className="text-xs text-slate-500 mt-1">Test combined control packages: both factors are scaled by the same %</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={jointMode}
                  onChange={(e) => setJointMode(e.target.checked)}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-slate-300 peer-focus:ring-2 peer-focus:ring-slate-400 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-slate-900"></div>
              </label>
            </div>
            {jointMode && (
              <div>
                <label className="block text-sm text-slate-600 mb-2">Also vary:</label>
                <select
                  value={coupledFactor}
                  onChange={(e) => setCoupledFactor(e.target.value as FAIRFactor)}
                  className="w-full px-4 py-2 bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-400"
                >
                  {factors.filter(f => f.id !== selectedFactor).map(f => (
                    <option key={f.id} value={f.id}>{f.label}</option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {/* Range Controls & Metric Mode */}
          <div className="bg-slate-50 rounded-xl p-6">
            <div className="grid grid-cols-3 gap-6">
              <div>
                <label className="block text-sm text-slate-600 mb-2">Minimum % of Baseline</label>
                <input
                  type="number"
                  value={rangeMin}
                  onChange={(e) => setRangeMin(Number(e.target.value))}
                  className="w-full px-4 py-2 bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-400"
                />
              </div>
              <div>
                <label className="block text-sm text-slate-600 mb-2">Maximum % of Baseline</label>
                <input
                  type="number"
                  value={rangeMax}
                  onChange={(e) => setRangeMax(Number(e.target.value))}
                  className="w-full px-4 py-2 bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-400"
                />
              </div>
              <div>
                <label className="block text-sm text-slate-600 mb-2">Metric Display</label>
                <div className="flex gap-2">
                  {(['mean', 'p50', 'p90'] as MetricMode[]).map(m => (
                    <button
                      key={m}
                      onClick={() => setMetricMode(m)}
                      className={`flex-1 px-3 py-2 text-sm rounded-lg transition-colors ${
                        metricMode === m ? 'bg-slate-900 text-white' : 'bg-white text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {m === 'mean' ? 'Mean' : m.toUpperCase()}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Chart */}
          <div className="bg-white border border-slate-200 rounded-xl p-6">
            <div className="mb-6">
              <h3 className="text-slate-900 mb-1">
                {selectedFactorData?.label} Impact on Annual Loss ({metricMode.toUpperCase()})
              </h3>
              <p className="text-sm text-slate-500">
                Testing {Math.min(rangeMin, rangeMax)}% to {Math.max(rangeMin, rangeMax)}% of baseline
                {jointMode && ` (coupled with ${coupledLabel})`}
              </p>
              <p className="text-xs text-slate-500 mt-2">
                Shaded area = P10–P90 of simulated annual loss at each test value
              </p>
            </div>

            {curveLoading && (
              <div className="flex items-center text-sm text-slate-500 mb-3">
                <Loader2 className="w-4 h-4 animate-spin mr-2" /> Running simulations…
              </div>
            )}
            {curveError && (
              <div className="bg-amber-50 border border-amber-200 rounded-lg px-4 py-3 text-sm text-amber-900 mb-3">
                Simulation engine unavailable ({curveError}). Sensitivity needs the engine; no estimates are shown.
              </div>
            )}
            {failedPoints.length > 0 && (
              <p className="text-xs text-amber-700 mb-3">
                Not shown: {failedPoints.map(p => `${p.scale_pct}%`).join(', ')}. {failedPoints[0].error}
              </p>
            )}

            <ResponsiveContainer width="100%" height={450}>
              <ComposedChart data={data}>
                <defs>
                  <linearGradient id="uncertaintyGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.2}/>
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.05}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis
                  dataKey="percentage"
                  label={{ value: '% of Baseline Value', position: 'insideBottom', offset: -10 }}
                  stroke="#94A3B8"
                  tick={{ fontSize: 12 }}
                />
                <YAxis
                  label={{ value: `Annual loss (${metricMode.toUpperCase()})`, angle: -90, position: 'insideLeft', offset: 0 }}
                  stroke="#94A3B8"
                  tick={{ fontSize: 12 }}
                  tickFormatter={(value) => `$${(value / 1000).toFixed(0)}K`}
                  width={95}
                />
                <Tooltip
                  formatter={(value: number | number[], name: string) => {
                    if (name === 'band' && Array.isArray(value)) {
                      return [`$${value[0].toLocaleString()} – $${value[1].toLocaleString()}`, 'P10–P90'];
                    }
                    if (Array.isArray(value)) return [value.join(' – '), name];
                    if (name === 'metric') return [`$${value.toLocaleString()}`, metricMode.toUpperCase()];
                    return [`$${value.toLocaleString()}`, name];
                  }}
                  contentStyle={{
                    backgroundColor: 'white',
                    border: '1px solid #E2E8F0',
                    borderRadius: '8px',
                  }}
                  labelFormatter={(label) => `${label}% of baseline`}
                />
                {/* P10–P90 band (range area: lower and upper edge per point) */}
                <Area
                  type="monotone"
                  dataKey={(d: (typeof data)[number]) => [d.aleP10, d.aleP90]}
                  name="band"
                  stroke="none"
                  fill="url(#uncertaintyGradient)"
                  fillOpacity={1}
                />
                {/* Main line */}
                <Line
                  type="monotone"
                  dataKey={getMetricValue}
                  name="metric"
                  stroke="#64748b"
                  strokeWidth={3}
                  dot={false}
                  activeDot={{ r: 6, fill: '#64748b', strokeWidth: 2, stroke: 'white' }}
                />
              </ComposedChart>
            </ResponsiveContainer>

            <div className="mt-6 text-xs text-slate-500 space-y-1">
              <p className="font-medium">How to interpret this chart</p>
              <p>
                • The horizontal axis is how much you scale the selected factor&apos;s distribution (as % of its current value).
              </p>
              <p>
                • The line shows the chosen annual-loss metric ({metricMode.toUpperCase()}) at each test point.
              </p>
              <p>
                • The shaded band is the P10–P90 range of simulated annual loss: the spread comes from the
                uncertainty in all inputs, not from the factor being tested.
              </p>
              <p className="mt-2 font-medium">Questions to ask when a curve looks steep:</p>
              <p>
                – Do we have good evidence for this input, or is it mostly expert judgement?
              </p>
              <p>
                – What real-world controls, processes, or data could reduce the uncertainty here?
              </p>
              <p>
                – If we invested to move this factor (e.g., cut susceptibility), would it materially shift annual loss or its tail?
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
