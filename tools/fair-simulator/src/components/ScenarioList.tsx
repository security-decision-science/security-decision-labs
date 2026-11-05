import { useState, useEffect } from 'react';
import { RiskScenario } from '../App.tsx';
import { Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, Scatter, ComposedChart, Legend } from 'recharts';

const COLORS = ['#64748b', '#94a3b8', '#475569', '#6b7280', '#71717a', '#78716c', '#737373', '#52525b'];

// @ts-ignore
const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'http://localhost:8000';

interface ScenarioListProps {
  scenarios: RiskScenario[];
  /** Per-scenario results computed by the Dashboard (engine, or labelled offline point estimates) */
  calculations: Record<string, { ale: number; lef: number }>;
  onSelectScenario: (scenario: RiskScenario) => void;
}

type ScenarioBenchmark = {
  median: number;
  p95?: number;
  source?: string;
};

const DEFAULT_IRIS_MEDIAN = 603000; // IRIS 2025 overall baseline

export function ScenarioList({ scenarios, calculations, onSelectScenario }: ScenarioListProps) {
  const [benchmarks, setBenchmarks] = useState<Record<string, ScenarioBenchmark>>({});
  const [loadingBenchmarks, setLoadingBenchmarks] = useState(false);

  useEffect(() => {
    async function fetchBenchmarks() {
      setLoadingBenchmarks(true);
      try {
        const benchmarkPromises = scenarios.map(async (scenario) => {
          try {
            const params = new URLSearchParams();
            params.append('industry', scenario.industry);
            if (scenario.incidentPattern) {
              params.append('incident_pattern', scenario.incidentPattern);
            }
            const response = await fetch(
              `${API_BASE_URL}/api/benchmarks/lm?${params.toString()}`
            );
            const result = await response.json();

            const patternData = result.incident_pattern;
            if (patternData && typeof patternData.median === 'number') {
              return {
                id: scenario.id,
                median: patternData.median,
                p95: typeof patternData.p90 === 'number' ? patternData.p90 : undefined,
                source: scenario.incidentPattern,
              };
            }

            const industryData = result.industry || result.overall_baseline || null;
            if (industryData && typeof industryData.median === 'number') {
              return {
                id: scenario.id,
                median: industryData.median,
                p95: typeof industryData.p95 === 'number' ? industryData.p95 : undefined,
                source: scenario.industry,
              };
            }

            return { id: scenario.id, median: DEFAULT_IRIS_MEDIAN };
          } catch (err) {
            console.error(`Failed to fetch benchmark for ${scenario.name}:`, err);
            return { id: scenario.id, median: DEFAULT_IRIS_MEDIAN };
          }
        });

        const results = await Promise.all(benchmarkPromises);
        const benchmarkMap: Record<string, ScenarioBenchmark> = {};
        results.forEach(({ id, ...rest }) => {
          benchmarkMap[id] = rest;
        });
        setBenchmarks(benchmarkMap);
      } catch (error) {
        console.error('Failed to fetch benchmarks:', error);
        const fallback: Record<string, ScenarioBenchmark> = {};
        scenarios.forEach(s => { fallback[s.id] = { median: DEFAULT_IRIS_MEDIAN }; });
        setBenchmarks(fallback);
      } finally {
        setLoadingBenchmarks(false);
      }
    }

    if (scenarios.length > 0) {
      fetchBenchmarks();
    }
  }, [scenarios]);

  const getScenarioBenchmark = (scenario: RiskScenario): ScenarioBenchmark => {
    const b = benchmarks[scenario.id];
    if (b && typeof b.median === 'number') {
      return b;
    }
    return { median: DEFAULT_IRIS_MEDIAN };
  };

  // Calculate metrics for each scenario
  const chartData = scenarios.map((scenario, index) => {
    const lef = calculations[scenario.id]?.lef ?? 0;
    const ale = calculations[scenario.id]?.ale ?? 0;
    const industryBenchmark = getScenarioBenchmark(scenario);

    return {
      name: scenario.name.length > 20 ? scenario.name.substring(0, 20) + '...' : scenario.name,
      fullName: scenario.name,
      industry: scenario.industry,
      lef: parseFloat(lef.toFixed(2)),
      ale: Math.round(ale),
      benchmark: industryBenchmark.median,
      benchmarkP95:
        typeof industryBenchmark.p95 === 'number' ? industryBenchmark.p95 : null,
      benchmarkSource: industryBenchmark.source || scenario.industry,
      scenario,
      color: COLORS[index % COLORS.length],
    };
  });

  return (
    <div className="space-y-6">
      {/* Scenario Risk Exposure */}
      <div className="bg-white border border-slate-200 rounded-xl p-8">
        <div className="mb-6">
          <h2 className="text-lg text-slate-900 mb-1">Scenario Risk Exposure</h2>
          <p className="text-sm text-slate-500">
            Annual loss exposure per scenario with IRIS 2025 benchmarks (by incident pattern where available, otherwise by industry) - click to view details
          </p>
        </div>
          {loadingBenchmarks && (
            <div className="mb-4 text-xs text-slate-500">
                Fetching IRIS 2025 industry benchmarks…
            </div>
          )}

        {scenarios.length === 0 ? (
          <div className="text-center py-16 text-slate-400">
            <p className="text-sm">No scenarios yet. Create your first risk scenario to see exposure analysis.</p>
          </div>
        ) : (
          <>
            <ResponsiveContainer width="100%" height={Math.max(300, scenarios.length * 80)}>
              <ComposedChart
                data={chartData}
                layout="vertical"
                margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={true} vertical={false} />
                <XAxis
                  type="number"
                  stroke="#94A3B8"
                  label={{ value: 'Annual Loss Exposure ($)', position: 'insideBottom', offset: -5, style: { fontSize: 12 } }}
                  tick={{ fontSize: 12 }}
                  tickFormatter={(value) => `$${(value / 1000).toFixed(0)}K`}
                />
                <YAxis
                  type="category"
                  dataKey="name"
                  stroke="#64748b"
                  width={180}
                  tick={{ fontSize: 13 }}
                />
                <Tooltip
  cursor={{ fill: '#F8FAFC' }}
  content={({ active, payload }) => {
    if (active && payload && payload.length) {
      const data = payload[0].payload;

      const ale =
        typeof data.ale === 'number' ? data.ale : 0;
      const benchmark =
        typeof data.benchmark === 'number' ? data.benchmark : DEFAULT_IRIS_MEDIAN;
      const benchmarkP95 =
        typeof data.benchmarkP95 === 'number' ? data.benchmarkP95 : null;

      const difference = ale - benchmark;
      const percentDiff =
        benchmark > 0 ? ((difference / benchmark) * 100).toFixed(1) : '0.0';

      return (
        <div className="bg-white border border-slate-200 shadow-lg rounded-lg p-4">
          <div className="text-sm text-slate-900 mb-1">{data.fullName}</div>
          <div className="text-xs text-slate-500 mb-2">{data.industry}</div>
          <div className="text-xs text-slate-600 space-y-1 mb-2">
            <div className="flex justify-between gap-6">
              <span>Your ALE:</span>
              <span className="text-slate-900">
                ${ale.toLocaleString()}
              </span>
            </div>
            <div className="flex justify-between gap-6">
              <span>IRIS median — {data.benchmarkSource}:</span>
              <span className="text-slate-700">
                ${benchmark.toLocaleString()}
              </span>
            </div>
            {benchmarkP95 !== null && (
              <div className="flex justify-between gap-6">
                <span>IRIS 95th percentile:</span>
                <span className="text-slate-700">
                  ${benchmarkP95.toLocaleString()}
                </span>
              </div>
            )}
            <div className="flex justify-between gap-6 pt-1 border-t border-slate-200">
              <span>Difference vs median:</span>
              <span className={difference > 0 ? 'text-slate-800' : 'text-slate-600'}>
                {difference > 0 ? '+' : ''}
                {percentDiff}%
              </span>
            </div>
          </div>
          <div className="text-xs text-slate-500 border-t border-slate-200 pt-2">
            Click to view details →
          </div>
        </div>
      );
    }
    return null;
  }}
/>
                <Legend
                  wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }}
                  iconType="circle"
                />
                <Bar
                  dataKey="ale"
                  name="Your ALE"
                  radius={[0, 4, 4, 0]}
                  onClick={(data) => onSelectScenario(data.scenario)}
                  cursor="pointer"
                >
                  {chartData.map((entry, index) => (
                    <Cell
                      key={`cell-${index}`}
                      fill={entry.color}
                      className="hover:opacity-70 transition-opacity"
                    />
                  ))}
                </Bar>
                <Scatter
                  dataKey="benchmark"
                  name="IRIS 2025 Benchmark"
                  fill="#0EABA9"
                  shape="circle"
                  r={6}
                />
              </ComposedChart>
            </ResponsiveContainer>

            <div className="mt-4 p-3 bg-slate-50 rounded-lg">
              <p className="text-xs text-slate-600">
                <strong>IRIS 2025 benchmarks</strong> (turquoise dots) show typical loss magnitude values
                for incidents in each sector based on 150,000+ real-world cyber events (2008-2024).
                Bars extending beyond the benchmark indicate higher-than-average loss estimates.
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}