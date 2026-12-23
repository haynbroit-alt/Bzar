import { assertMicroUsdc } from './money.js';

function validateEntry(entry, kind) {
  if (!entry || typeof entry !== 'object' || typeof entry.id !== 'string' || !entry.id) {
    throw new TypeError(`${kind}: identifiant manquant.`);
  }
  if (typeof entry.label !== 'string' || !entry.label.trim()) {
    throw new TypeError(`${kind}: libellé manquant.`);
  }
  return entry;
}

function sumUnique(entries, { kind, amountField, eligible }) {
  if (!Array.isArray(entries)) throw new TypeError(`${kind}: la liste est invalide.`);
  const seen = new Set();
  let total = 0n;
  for (const raw of entries) {
    const entry = validateEntry(raw, kind);
    if (seen.has(entry.id)) throw new TypeError(`${kind}: identifiant dupliqué (${entry.id}).`);
    seen.add(entry.id);
    const amount = assertMicroUsdc(entry[amountField], { field: `${kind} ${entry.id}` });
    if (eligible(entry)) total += amount;
  }
  return total;
}

function roundHalfUp(numerator, denominator) {
  return (numerator + denominator / 2n) / denominator;
}

/**
 * Compute the cash runway from a complete finalized balance only.
 * confirmedMicro is the sum of initialized token accounts; frozenMicro is reported
 * separately and is already excluded from confirmedMicro by the RPC parser.
 * Open obligations are remaining amounts, including overdue items. The monthly
 * burn input represents other recurring spending excluding these obligations.
 * Expected/pending inflows are reported separately and never enter any formula.
 */
export function computeRunway({
  confirmedMicro = null,
  frozenMicro = 0n,
  reserveMicro = 0n,
  monthlyBurnMicro = null,
  obligations = [],
  expectedPayments = [],
  snapshotState = 'unknown',
} = {}) {
  assertMicroUsdc(reserveMicro, { field: 'réserve' });
  assertMicroUsdc(frozenMicro, { field: 'USDC gelés' });
  if (monthlyBurnMicro !== null) assertMicroUsdc(monthlyBurnMicro, { field: 'dépenses mensuelles' });

  const obligationsMicro = sumUnique(obligations, {
    kind: 'obligation',
    amountField: 'remainingMicro',
    eligible: (entry) => entry.status === 'open',
  });
  const pendingMicro = sumUnique(expectedPayments, {
    kind: 'paiement attendu',
    amountField: 'amountMicro',
    eligible: (entry) => entry.status === 'pending',
  });

  if (confirmedMicro === null) {
    return {
      state: snapshotState === 'failed' ? 'failed' : 'unknown',
      confirmedMicro: null,
      frozenMicro,
      obligationsMicro,
      reserveMicro,
      pendingMicro,
      rawNetMicro: null,
      availableMicro: null,
      deficitMicro: null,
      runwayDaysTenths: null,
    };
  }
  assertMicroUsdc(confirmedMicro, { field: 'solde confirmé' });

  const rawNetMicro = confirmedMicro - obligationsMicro - reserveMicro;
  const availableMicro = rawNetMicro > 0n ? rawNetMicro : 0n;
  const deficitMicro = rawNetMicro < 0n ? -rawNetMicro : 0n;
  let runwayDaysTenths = null;
  if (availableMicro === 0n) {
    runwayDaysTenths = 0n;
  } else if (monthlyBurnMicro !== null && monthlyBurnMicro > 0n) {
    // Product convention: one modeled month = 30 days. Round to nearest 0.1 day.
    runwayDaysTenths = roundHalfUp(availableMicro * 300n, monthlyBurnMicro);
  }

  return {
    state: snapshotState === 'stale' ? 'stale' : 'complete',
    confirmedMicro,
    frozenMicro,
    obligationsMicro,
    reserveMicro,
    pendingMicro,
    rawNetMicro,
    availableMicro,
    deficitMicro,
    runwayDaysTenths,
  };
}

/**
 * Pure, non-destructive "What-if / Stress-test" calculation.
 * Never mutates stored obligations, reserve or monthly burn.
 */
export function computeStressRunway(
  params = {},
  { burnIncreasePercent = 0, extraShockMicro = 0n } = {},
) {
  if (!Number.isInteger(burnIncreasePercent) || burnIncreasePercent < 0 || burnIncreasePercent > 200) {
    throw new RangeError('Pourcentage de hausse des charges invalide (0 à 200 %).');
  }
  assertMicroUsdc(extraShockMicro, { field: 'imprévu / retard client' });

  const baseReserve = params.reserveMicro ?? 0n;
  assertMicroUsdc(baseReserve, { field: 'réserve' });
  const baseBurn = params.monthlyBurnMicro ?? null;
  if (baseBurn !== null) assertMicroUsdc(baseBurn, { field: 'dépenses mensuelles' });

  const stressedBurnMicro = baseBurn !== null
    ? roundHalfUp(baseBurn * BigInt(100 + burnIncreasePercent), 100n)
    : null;
  const stressedReserveMicro = baseReserve + extraShockMicro;

  const stressed = computeRunway({
    ...params,
    reserveMicro: stressedReserveMicro,
    monthlyBurnMicro: stressedBurnMicro,
  });

  return {
    ...stressed,
    burnIncreasePercent,
    extraShockMicro,
    stressedBurnMicro,
  };
}
