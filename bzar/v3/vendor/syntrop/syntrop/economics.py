"""Transparent unit-economics & stress-test model for SYNTROP-1 and SYNTROP-MESH.

IMPORTANT: Every baseline figure below is a *modeled engineering projection* reproduced
from the SYNTROP (29 p.) and SYNTROP-MESH (42 p.) technical documents (December 2026
reference tariffs). They are NOT guaranteed revenues and explicitly depend on signed
recurring B2B contracts (fiat/USDC) and local regulatory compliance.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EconomicsProfile:
    key: str
    name: str
    source_doc: str
    currency: str
    capex: float
    depreciation_years: float
    energy_kwh_year: float
    base_electricity_price: float
    fixed_opex_year: float
    gross_revenue_b2b_year: float
    gross_revenue_token_year: float
    afrr_exposed_share: float
    vital_cost_year: float
    note: str

    @property
    def base_gross_revenue(self) -> float:
        return round(self.gross_revenue_b2b_year + self.gross_revenue_token_year, 2)

    @property
    def base_opex(self) -> float:
        return round(self.energy_kwh_year * self.base_electricity_price + self.fixed_opex_year, 2)

    @property
    def base_ebitda(self) -> float:
        return round(self.base_gross_revenue - self.base_opex, 2)


@dataclass(frozen=True)
class StressTestResult:
    profile_key: str
    profile_name: str
    currency: str
    b2b_utilization: float
    afrr_discount: float
    token_shock: float
    electricity_price: float
    gross_revenue: float
    energy_cost: float
    total_opex: float
    ebitda: float
    depreciation: float
    ebit: float
    payback_years: float | None
    revenue_per_kwh: float
    self_financing_ratio: float
    profitable_after_depreciation: bool
    caveat: str


PROFILES: dict[str, EconomicsProfile] = {
    "syntrop-1": EconomicsProfile(
        key="syntrop-1",
        name="SYNTROP-1 Central (France C&I 100 kW BESS, DIN-rail, asset-light)",
        source_doc="SYNTROP (PDF 1, Section 4.2, row D2 — France Dec 2026)",
        currency="EUR",
        capex=2400.0,
        depreciation_years=5.0,
        energy_kwh_year=122.64,
        base_electricity_price=0.2001,
        fixed_opex_year=84.46,  # 24 EUR connectivity + ~60 EUR gas/reserve -> total OpEx 109 EUR
        gross_revenue_b2b_year=1700.0,  # ~82% B2B fiat/USDC (BESS optimization + metered oracles)
        gross_revenue_token_year=375.0,  # ~18% GEODNET RTK 1x base (375 EUR/yr in PDF 1 row B1)
        afrr_exposed_share=0.50,
        vital_cost_year=48.54,  # Electricity (~24.54 EUR) + 1NCE connectivity (24 EUR) => 42.75x
        note="Modeled projection (BOM ~1,900 EUR, deployed CAPEX 2,400 EUR, 14 W avg). Requires host C&I BESS contract.",
    ),
    "android-mesh": EconomicsProfile(
        key="android-mesh",
        name="SYNTROP-Mobile (Recycled battery-less Android L1/L5 + Multi-Oracle, Europe)",
        source_doc="SYNTROP-MESH (PDF 2, Section 5.2, row 1b — Europe Dec 2026)",
        currency="USD",
        capex=126.0,
        depreciation_years=4.5,
        energy_kwh_year=39.4,
        base_electricity_price=0.23,
        fixed_opex_year=31.29,  # Total cash OpEx = 40.35 USD/yr
        gross_revenue_b2b_year=108.0,  # 75% fiat/USDC rule ($12/mo = $144/yr)
        gross_revenue_token_year=36.0,  # 25% token/protocol incentives
        afrr_exposed_share=0.0,
        vital_cost_year=62.07,  # Matches 2.32x vital self-financing ratio in PDF 2
        note="Modeled projection (4.5 W avg, Android Device Owner / EMM kiosk). Single-app DePIN yields negative EBITDA (-$20.29/yr).",
    ),
    "lan-pc": EconomicsProfile(
        key="lan-pc",
        name="Mini-PC LAN Coordinator (Mac mini M4 / Jetson Orin Nano Super, Europe)",
        source_doc="SYNTROP-MESH (PDF 2, Section 5.2, row 3 — Europe Dec 2026)",
        currency="USD",
        capex=620.0,
        depreciation_years=5.0,
        energy_kwh_year=157.7,
        base_electricity_price=0.23,
        fixed_opex_year=42.80,  # Total cash OpEx = 79.07 USD/yr
        gross_revenue_b2b_year=432.0,  # 80% fiat/USDC B2B local LAN aggregation
        gross_revenue_token_year=108.0,  # 20% token/protocol incentives
        afrr_exposed_share=0.0,
        vital_cost_year=178.22,  # Matches 3.03x vital self-financing ratio in PDF 2
        note="Modeled projection (LAN-only model splitting; WAN token splitting fails due to ~75% latency overhead).",
    ),
    "edge-din": EconomicsProfile(
        key="edge-din",
        name="SYNTROP-Edge Industrial (DIN-rail BESS 100 kW + RTK + uPMU, Europe USD)",
        source_doc="SYNTROP-MESH (PDF 2, Section 5.2, row 4 — Europe Dec 2026)",
        currency="USD",
        capex=2560.0,
        depreciation_years=7.0,
        energy_kwh_year=122.6,
        base_electricity_price=0.23,
        fixed_opex_year=96.15,  # Total cash OpEx = 124.35 USD/yr
        gross_revenue_b2b_year=1816.3,  # 82% fiat/USDC (PDF 2 Section 5.2)
        gross_revenue_token_year=398.7,  # 18% token/RTK incentives
        afrr_exposed_share=0.50,
        vital_cost_year=413.25,  # Matches 5.36x vital self-financing ratio in PDF 2
        note="Modeled projection (USD equivalent of SYNTROP-1 in SYNTROP-MESH). Exposed to French aFRR cannibalization if BESS share is unhedged.",
    ),
    "flagship-new": EconomicsProfile(
        key="flagship-new",
        name="New Dedicated Flagship Smartphone (Counter-example, Europe)",
        source_doc="SYNTROP-MESH (PDF 2, Section 5.2, row 1c — Europe Dec 2026)",
        currency="USD",
        capex=1102.5,
        depreciation_years=4.0,
        energy_kwh_year=52.6,
        base_electricity_price=0.23,
        fixed_opex_year=135.55,  # Total cash OpEx = 147.65 USD/yr
        gross_revenue_b2b_year=126.0,
        gross_revenue_token_year=42.0,
        afrr_exposed_share=0.0,
        vital_cost_year=311.11,  # Matches 0.54x vital self-financing ratio in PDF 2
        note="Counter-example from PDF 2: buying a new flagship phone loses -$255.28/yr EBIT (54.2 yr payback). Do not buy new phones for DePIN.",
    ),
}


def list_profiles() -> list[EconomicsProfile]:
    """Return all available modeled unit-economics profiles."""
    return list(PROFILES.values())


def stress_test(
    profile_key: str,
    *,
    b2b_utilization: float = 1.0,
    afrr_discount: float = 0.0,
    token_shock: float = 0.0,
    electricity_price: float | None = None,
) -> StressTestResult:
    """Run a deterministic sensitivity / stress test on a SYNTROP unit-economics profile.

    Args:
        profile_key: One of `PROFILES` keys (e.g. `syntrop-1`, `android-mesh`, `lan-pc`, `edge-din`).
        b2b_utilization: Fraction of modeled B2B contract revenue realized (0.0 to 2.0; 1.0 = baseline).
        afrr_discount: Fractional revenue haircut on the aFRR-exposed B2B share (0.0 to 1.0; e.g. 0.4 = -40%).
        token_shock: Fractional haircut on token-denominated revenue (0.0 to 1.0; e.g. 0.8 = -80% crash).
        electricity_price: Override electricity tariff (currency/kWh); defaults to profile's Dec 2026 baseline.
    """
    if profile_key not in PROFILES:
        valid = ", ".join(sorted(PROFILES))
        raise KeyError(f"Unknown profile '{profile_key}'. Valid profiles: {valid}")
    if not (0.0 <= b2b_utilization <= 2.5):
        raise ValueError("b2b_utilization must be between 0.0 and 2.5")
    if not (0.0 <= afrr_discount <= 1.0):
        raise ValueError("afrr_discount must be between 0.0 and 1.0")
    if not (0.0 <= token_shock <= 1.0):
        raise ValueError("token_shock must be between 0.0 and 1.0")

    p = PROFILES[profile_key]
    elec_price = p.base_electricity_price if electricity_price is None else float(electricity_price)
    if elec_price < 0.0:
        raise ValueError("electricity_price must be non-negative")

    afrr_part = p.gross_revenue_b2b_year * p.afrr_exposed_share * (1.0 - afrr_discount)
    non_afrr_b2b = p.gross_revenue_b2b_year * (1.0 - p.afrr_exposed_share)
    effective_b2b = (afrr_part + non_afrr_b2b) * b2b_utilization
    effective_token = p.gross_revenue_token_year * (1.0 - token_shock)
    gross_revenue = effective_b2b + effective_token

    energy_cost = p.energy_kwh_year * elec_price
    total_opex = energy_cost + p.fixed_opex_year
    ebitda = gross_revenue - total_opex
    depreciation = p.capex / p.depreciation_years
    ebit = ebitda - depreciation
    payback = (p.capex / ebitda) if ebitda > 0 else None
    rev_per_kwh = gross_revenue / p.energy_kwh_year if p.energy_kwh_year > 0 else 0.0

    # Adjust vital cost by delta in electricity cost
    adjusted_vital = p.vital_cost_year + (energy_cost - p.energy_kwh_year * p.base_electricity_price)
    self_fin = gross_revenue / adjusted_vital if adjusted_vital > 0 else 0.0

    return StressTestResult(
        profile_key=p.key,
        profile_name=p.name,
        currency=p.currency,
        b2b_utilization=b2b_utilization,
        afrr_discount=afrr_discount,
        token_shock=token_shock,
        electricity_price=round(elec_price, 4),
        gross_revenue=round(gross_revenue, 2),
        energy_cost=round(energy_cost, 2),
        total_opex=round(total_opex, 2),
        ebitda=round(ebitda, 2),
        depreciation=round(depreciation, 2),
        ebit=round(ebit, 2),
        payback_years=round(payback, 2) if payback is not None else None,
        revenue_per_kwh=round(rev_per_kwh, 2),
        self_financing_ratio=round(self_fin, 2),
        profitable_after_depreciation=ebit > 0,
        caveat="MODELED PROJECTION ONLY — requires signed recurring B2B clients; not a revenue guarantee.",
    )
