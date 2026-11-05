import { useState, useEffect, useCallback } from 'react';
import { RiskScenario } from '../App.tsx';
import { fairApi, type AggregationResponse, type FAIRCalculationRequest } from '@/utils/fairApi.ts';
import { scenarioToCalculationRequest } from '@/hooks/useFairCalculation.ts';
import { Loader2, TrendingDown, AlertTriangle, Info } from 'lucide-react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from 'recharts';

interface PortfolioAggregationProps {
  scenarios: RiskScenario[];
}

const fmt = (v: number) => {
  const abs = Math.abs(v);
  if (abs >= 1_000_000) return `~$${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `~$${Math.round(abs / 1_000)}K`;
  return `~$${Math.round(abs)}`;
};

export function PortfolioAggregation({ scenarios }: PortfolioAggregationProps) {
  const [correlation, setCorrelation] = useState(0.3);
  const [sliderValue, setSliderValue] = useState(0.3);
  const [independentResult, setIndependentResult] = useState<AggregationResponse | null>(null);
  const [correlatedResult, setCorrelatedResult] = useState<AggregationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const buildRequests = useCallback((): Record<string, FAIRCalculationRequest> => {
    const reqs: Record<string, FAIRCalculationRequest> = {};
    scenarios.forEach(s => {
      reqs[s.id] = scenarioToCalculationRequest(s);
    });
    return reqs;
  }, [scenarios]);

  useEffect(() => {
    if (scenarios.length < 2) return;

    let cancelled = false;
    async function run() {
      setLoading(true);
      setError(null);
      try {
        const reqs = buildRequests();
        const [indep, corr] = await Promise.all([
          fairApi.aggregate(reqs, 0),
          fairApi.aggregate(reqs, correlation),
        ]);
        if (!cancelled) {
          setIndependentResult(indep);
          setCorrelatedResult(corr);
        }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Aggregation failed');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    run();
    return () => { cancelled = true; };
  }, [scenarios, correlation, buildRequests]);

  if (scenarios.length < 2) return null;

  if (error) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-8">
        <div className="text-sm text-red-600 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" />
          Portfolio aggregation requires the backend — {error}
        </div>
      </div>
    );
  }

  if (!independentResult || !correlatedResult) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-8">
        <div className="flex items-center justify-center py-8">
          <Loader2 className="w-6 h-6 text-slate-400 animate-spin" />
          <span className="ml-3 text-sm text-slate-600">Running Monte Carlo aggregation...</span>
        </div>
      </div>
    );
  }

  const sumOfP90s = independentResult.sum_of_individual_p90s;
  const aggregatedP90Independent = independentResult.total_ale.p90;
  const aggregatedP90Correlated = correlatedResult.total_ale.p90;

  const divBenefitPct = sumOfP90s > 0
    ? ((sumOfP90s - aggregatedP90Independent) / sumOfP90s) * 100
    : 0;

  const phantomRisk = sumOfP90s - aggregatedP90Independent;
  const phantomRiskCorrelated = sumOfP90s - aggregatedP90Correlated;

  const percentiles = ['P10', 'P50', 'P90', 'P95', 'P99'] as const;
  const pKeys = ['p10', 'p50', 'p90', 'p95', 'p99'] as const;

  const comparisonData = percentiles.map((label, i) => ({
    percentile: label,
    independent: independentResult.total_ale[pKeys[i]],
    correlated: correlatedResult.total_ale[pKeys[i]],
  }));

  const chartData = [
    {
      label: 'Sum of individual P90s',
      value: sumOfP90s,
      color: '#94a3b8',
    },
    {
      label: `Correlated (ρ=${correlation})`,
      value: aggregatedP90Correlated,
      color: '#64748b',
    },
    {
      label: 'Independent (ρ=0)',
      value: aggregatedP90Independent,
      color: '#475569',
    },
  ];

  return (
    <div className={`bg-white border border-slate-200 rounded-xl p-8 space-y-6 transition-opacity ${loading ? 'opacity-60' : ''}`}>
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg text-slate-900 mb-1">Portfolio Aggregation</h2>
          <p className="text-sm text-slate-500">
            Summation vs. Monte Carlo aggregation across portfolio scenarios
          </p>
        </div>
      </div>

      {/* Correlation slider */}
      <div className="bg-slate-50 rounded-lg p-4">
        <div className="flex items-center justify-between mb-2">
          <label className="text-sm text-slate-700">
            Assumed correlation (ρ)
          </label>
          <span className="text-sm font-mono text-slate-900 bg-white px-2 py-0.5 rounded border border-slate-200">
            {sliderValue.toFixed(2)}
          </span>
        </div>
        <input
          type="range"
          min="0"
          max="0.8"
          step="0.05"
          value={sliderValue}
          onChange={(e) => setSliderValue(parseFloat(e.target.value))}
          onMouseUp={() => setCorrelation(sliderValue)}
          onTouchEnd={() => setCorrelation(sliderValue)}
          className="w-full accent-slate-700"
        />
        <div className="flex justify-between text-xs text-slate-400 mt-1">
          <span>Independent (ρ=0)</span>
          <span>Moderate (ρ=0.3)</span>
          <span>High (ρ=0.8)</span>
        </div>
      </div>

      {/* Diversification benefit highlight */}
      <div className="bg-slate-50 border border-slate-200 rounded-lg p-5">
        <div className="flex items-start gap-3">
          <TrendingDown className="w-5 h-5 text-slate-600 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <div className="text-sm text-slate-700 mb-1">
              Diversification Benefit
            </div>
            <div className="text-2xl text-slate-900 mb-2">
              {Math.round(divBenefitPct)}% overstatement
            </div>
            <p className="text-sm text-slate-600">
              Summing individual scenario P90s yields {fmt(sumOfP90s)}.
              Monte Carlo aggregation produces a portfolio P90 of {fmt(aggregatedP90Independent)} — a difference
              of {fmt(phantomRisk)}, because worst cases across scenarios rarely coincide.
              {correlation > 0 && phantomRiskCorrelated > 0 && (
                <> At ρ={correlation}, the aggregated P90 is {fmt(aggregatedP90Correlated)}, still {fmt(phantomRiskCorrelated)} below the naive sum.</>
              )}
            </p>
          </div>
        </div>
      </div>

      {/* P90 comparison chart */}
      <div>
        <h3 className="text-sm text-slate-700 mb-3">P90 Comparison</h3>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fontSize: 12 }}
              tickFormatter={(v) => fmt(v)}
              stroke="#94A3B8"
            />
            <YAxis
              type="category"
              dataKey="label"
              width={200}
              tick={{ fontSize: 12 }}
              stroke="#64748b"
            />
            <Tooltip
              formatter={(value: number) => fmt(value)}
              contentStyle={{
                backgroundColor: 'white',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '13px',
              }}
            />
            <Bar dataKey="value" radius={[0, 4, 4, 0]}>
              {chartData.map((entry, i) => (
                <Cell key={i} fill={entry.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Full percentile comparison table */}
      <div>
        <h3 className="text-sm text-slate-700 mb-3">Full Distribution Comparison</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200">
                <th className="text-left py-2 px-3 text-slate-500 font-medium">Percentile</th>
                <th className="text-right py-2 px-3 text-slate-500 font-medium">Independent (ρ=0)</th>
                <th className="text-right py-2 px-3 text-slate-500 font-medium">Correlated (ρ={correlation})</th>
                <th className="text-right py-2 px-3 text-slate-500 font-medium">Δ</th>
              </tr>
            </thead>
            <tbody>
              {comparisonData.map((row) => {
                const delta = row.correlated - row.independent;
                const deltaPct = row.independent > 0
                  ? Math.round((delta / row.independent) * 100)
                  : 0;
                return (
                  <tr key={row.percentile} className="border-b border-slate-100">
                    <td className="py-2 px-3 text-slate-700 font-mono">{row.percentile}</td>
                    <td className="py-2 px-3 text-right text-slate-900">{fmt(row.independent)}</td>
                    <td className="py-2 px-3 text-right text-slate-900">{fmt(row.correlated)}</td>
                    <td className="py-2 px-3 text-right text-slate-500">
                      {deltaPct > 0 ? '+' : ''}{deltaPct}%
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Methodology note */}
      <div className="flex items-start gap-2 p-3 bg-slate-50 rounded-lg">
        <Info className="w-4 h-4 text-slate-400 flex-shrink-0 mt-0.5" />
        <p className="text-xs text-slate-500">
          "Sum of individual P90s" adds each scenario's 90th percentile loss as if every worst case happens at the same
          time. Monte Carlo aggregation simulates all scenarios together (100K draws), capturing the reality that bad
          outcomes don't perfectly coincide. The gap between the two is the diversification benefit — risk your
          register is overstating. Correlated aggregation uses a Gaussian copula to model how much scenarios
          move together.
        </p>
      </div>
    </div>
  );
}
