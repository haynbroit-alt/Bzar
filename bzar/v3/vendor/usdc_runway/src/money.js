export const USDC_DECIMALS = 6;
export const USDC_SCALE = 1_000_000n;
export const UINT64_MAX = (1n << 64n) - 1n;

/** Parse a positive-or-zero decimal string into exact USDC base units. */
export function parseUsdc(value) {
  if (typeof value !== 'string') {
    throw new TypeError('Le montant doit être saisi comme texte décimal.');
  }
  const normalized = value.trim().replace(',', '.');
  if (!normalized || !/^\d+(?:\.\d{1,6})?$/.test(normalized)) {
    throw new TypeError('Saisis un montant USDC positif ou nul, avec au plus 6 décimales.');
  }
  const [whole, fraction = ''] = normalized.split('.');
  const micro = BigInt(whole) * USDC_SCALE + BigInt(fraction.padEnd(USDC_DECIMALS, '0') || '0');
  if (micro > UINT64_MAX) {
    throw new RangeError('Le montant dépasse la limite prise en charge.');
  }
  return micro;
}

export function assertMicroUsdc(value, { allowNegative = false, field = 'montant' } = {}) {
  if (typeof value !== 'bigint') {
    throw new TypeError(`${field} doit être représenté par un entier BigInt en micro-USDC.`);
  }
  if (!allowNegative && value < 0n) {
    throw new RangeError(`${field} ne peut pas être négatif.`);
  }
  return value;
}

/** Exact display formatter; grouping and decimal separators are locale-aware. */
export function formatUsdc(micro, locale = 'fr-FR', { currency = true } = {}) {
  assertMicroUsdc(micro, { allowNegative: true });
  const negative = micro < 0n;
  const absolute = negative ? -micro : micro;
  const whole = absolute / USDC_SCALE;
  const remainder = absolute % USDC_SCALE;
  let fraction = remainder.toString().padStart(USDC_DECIMALS, '0');
  while (fraction.length > 2 && fraction.endsWith('0')) fraction = fraction.slice(0, -1);
  const groupFormatter = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });
  const decimal = new Intl.NumberFormat(locale, { minimumFractionDigits: 1 }).formatToParts(1.1).find((part) => part.type === 'decimal')?.value ?? '.';
  const formatted = `${negative ? '−' : ''}${groupFormatter.format(whole)}${decimal}${fraction}`;
  return currency ? `${formatted} USDC` : formatted;
}

export function formatDaysTenths(daysTenths, locale = 'fr-FR') {
  if (typeof daysTenths !== 'bigint' || daysTenths < 0n) {
    throw new TypeError('La durée doit être un entier positif en dixièmes de jour.');
  }
  const whole = daysTenths / 10n;
  const fraction = (daysTenths % 10n).toString();
  const decimal = new Intl.NumberFormat(locale, { minimumFractionDigits: 1 }).formatToParts(1.1).find((part) => part.type === 'decimal')?.value ?? ',';
  return `${new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(whole)}${decimal}${fraction} j`;
}

export function parseStoredMicro(value, field = 'montant stocké') {
  if (typeof value !== 'string' || !/^(0|[1-9]\d*)$/.test(value)) {
    throw new TypeError(`${field} doit être une chaîne d’unités entières.`);
  }
  const parsed = BigInt(value);
  if (parsed > UINT64_MAX) throw new RangeError(`${field} dépasse la limite prise en charge.`);
  return parsed;
}
