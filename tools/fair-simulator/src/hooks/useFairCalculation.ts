/**
 * React Hook for FAIR Calculations
 * Provides methods to calculate FAIR metrics using the risk_service API
 */

import { useState, useCallback } from 'react';
import { fairApi, type FAIRCalculationRequest, type FAIRCalculationResponse } from '@/utils/fairApi.ts';
import { RiskScenario } from '../App.tsx';

interface CalculationState {
  loading: boolean;
  error: string | null;
  result: FAIRCalculationResponse | null;
}

type RangeKey = keyof NonNullable<RiskScenario['ranges']>;

/**
 * Spread used when a scenario has no P10/P90 range for a factor:
 * P10 = P50 × low, P90 = P50 × high (percent factors capped at 100).
 * These are defaults, not estimates; `defaultedFactors` lists where they apply.
 */
export const DEFAULT_SPREADS: Record<RangeKey, { low: number; high: number }> = {
  tef: { low: 0.5, high: 2 },
  susceptibility: { low: 0.7, high: 1.3 },
  productivity: { low: 0.6, high: 2.5 },
  response: { low: 0.6, high: 2.5 },
  replacement: { low: 0.6, high: 2.5 },
  fines: { low: 0.4, high: 4 },
  competitiveAdvantage: { low: 0.4, high: 4 },
  reputation: { low: 0.4, high: 4 },
  slef: { low: 0.7, high: 1.3 },
};

const PERCENT_KEYS: RangeKey[] = ['susceptibility', 'slef'];

const POINT_VALUE: Record<RangeKey, (s: Partial<RiskScenario>) => number | undefined> = {
  tef: s => s.threatEventFrequency,
  susceptibility: s => s.susceptibility,
  productivity: s => s.productivity,
  response: s => s.response,
  replacement: s => s.replacement,
  fines: s => s.fines,
  competitiveAdvantage: s => s.competitiveAdvantage,
  reputation: s => s.reputation,
  slef: s => s.slef,
};

/**
 * P10/P50/P90 for one factor: P50 is the scenario's point value; P10/P90
 * come from `scenario.ranges` when set, otherwise from DEFAULT_SPREADS.
 */
function percentiles(scenario: Partial<RiskScenario>, key: RangeKey) {
  const p50 = POINT_VALUE[key](scenario) ?? 0;
  const range = scenario.ranges?.[key];
  if (range) {
    return { p10: range.p10, p50, p90: range.p90 };
  }
  const { low, high } = DEFAULT_SPREADS[key];
  const p90 = p50 * high;
  return { p10: p50 * low, p50, p90: PERCENT_KEYS.includes(key) ? Math.min(100, p90) : p90 };
}

/** Factors that are set but have no P10/P90 range, so the default spread is used. */
export function defaultedFactors(scenario: Partial<RiskScenario>): RangeKey[] {
  return (Object.keys(POINT_VALUE) as RangeKey[]).filter(
    key => (POINT_VALUE[key](scenario) ?? 0) > 0 && !scenario.ranges?.[key],
  );
}

/**
 * Convert RiskScenario to FAIRCalculationRequest
 */
export function scenarioToCalculationRequest(scenario: Partial<RiskScenario>): FAIRCalculationRequest {
  const lossForm = (key: RangeKey) => ((POINT_VALUE[key](scenario) ?? 0) > 0 ? percentiles(scenario, key) : undefined);
  const model = scenario.tefModel ?? 'poisson';
  const decomposition = scenario.tefDecomposition;
  return {
    tef: {
      percentiles: percentiles(scenario, 'tef'),
      model,
      dispersion: model !== 'poisson' && scenario.tefDispersion ? scenario.tefDispersion : undefined,
      ...(decomposition && {
        decompose: true,
        contact_frequency: decomposition.contactFrequency,
        prob_action: decomposition.probAction,
      }),
    },
    susceptibility: {
      percentiles: percentiles(scenario, 'susceptibility'),
    },
    loss_forms: {
      productivity: lossForm('productivity'),
      response: lossForm('response'),
      replacement: lossForm('replacement'),
      fines: lossForm('fines'),
      competitive_advantage: lossForm('competitiveAdvantage'),
      reputation: lossForm('reputation'),
    },
    slef: scenario.slef ? { percentiles: percentiles(scenario, 'slef') } : undefined,
    time_horizon_years: 1.0,
    currency: 'USD',
    n_simulations: 100000,
  };
}

/**
 * Hook for FAIR calculations
 */
export function useFairCalculation() {
  const [state, setState] = useState<CalculationState>({
    loading: false,
    error: null,
    result: null,
  });

  const calculate = useCallback(async (scenario: Partial<RiskScenario>) => {
    setState({ loading: true, error: null, result: null });

    try {
      const request = scenarioToCalculationRequest(scenario);
      const result = await fairApi.calculate(request);
      
      setState({ loading: false, error: null, result });
      return result;
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Calculation failed';
      setState({ loading: false, error: errorMessage, result: null });
      throw error;
    }
  }, []);

  const reset = useCallback(() => {
    setState({ loading: false, error: null, result: null });
  }, []);

  return {
    calculate,
    reset,
    loading: state.loading,
    error: state.error,
    result: state.result,
  };
}

/**
 * Offline fallback when risk_service is unavailable: the annual loss at the
 * median inputs, TEF × susceptibility × (primary + SLEF × secondary).
 * A point estimate, not a simulation, so no percentiles are returned.
 */
export function calculateClientSide(scenario: RiskScenario) {
  const lef = scenario.threatEventFrequency * (scenario.susceptibility / 100);
  
  const primaryLoss = scenario.productivity + scenario.response + scenario.replacement;
  const secondaryLoss = scenario.fines + scenario.competitiveAdvantage + scenario.reputation;
  const slee = primaryLoss + (secondaryLoss * (scenario.slef / 100));
  
  const ale = lef * slee;

  return { lef, slee, ale };
}
