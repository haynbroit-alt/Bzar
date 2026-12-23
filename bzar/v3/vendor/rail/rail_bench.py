"""Local, deterministic RAIL unit-economics bench. No network or payments."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from enum import Enum
from typing import Any, Iterable


class _Unknown:
    def __repr__(self) -> str:
        return "UNKNOWN"

    def __bool__(self) -> bool:
        raise TypeError("UNKNOWN has no truth value; handle it explicitly")


class _NotLinear:
    def __repr__(self) -> str:
        return "NOT_LINEAR"


UNKNOWN = _Unknown()
NOT_LINEAR = _NotLinear()


class CurrencyMismatch(ValueError):
    """Raised instead of converting or adding unlike currencies."""


class InvalidScenario(ValueError):
    """Raised for invalid amounts, rates, counts, or model inputs."""


def decimal(value: str | Decimal) -> Decimal:
    if isinstance(value, float):
        raise TypeError("Use str or Decimal; float is not accepted")
    try:
        result = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise InvalidScenario(f"Invalid decimal: {value!r}") from exc
    if not result.is_finite():
        raise InvalidScenario("Decimal must be finite")
    return result


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
            raise TypeError("Money.amount must be a finite Decimal")
        if not self.currency or self.currency.strip() != self.currency:
            raise InvalidScenario("Currency code must be non-empty and normalized")

    @classmethod
    def of(cls, amount: str | Decimal, currency: str) -> "Money":
        return cls(decimal(amount), currency)

    @classmethod
    def zero(cls, currency: str) -> "Money":
        return cls(Decimal("0"), currency)

    def _same_currency(self, other: "Money") -> None:
        if self.currency != other.currency:
            raise CurrencyMismatch(
                f"No implicit conversion: {self.currency} != {other.currency}"
            )

    def __add__(self, other: "Money") -> "Money":
        self._same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def __mul__(self, factor: str | Decimal) -> "Money":
        return Money(self.amount * decimal(factor), self.currency)

    def __rmul__(self, factor: str | Decimal) -> "Money":
        return self * factor

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"


def _valid_count(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidScenario(f"{name} must be a non-negative integer")
    return value


def _valid_rate(value: Decimal, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or not (0 <= value <= 1):
        raise InvalidScenario(f"{name} must be a finite Decimal in [0, 1]")
    return value


class PricingModel(str, Enum):
    PER_EVENT = "per-event/API fee"
    SUBSCRIPTION = "subscription + quota/overage"
    GAIN_SHARE = "gain-share vs frozen baseline"
    MARKETPLACE = "marketplace/attribution commission"
    FIXED_DELIVERABLE = "fixed price per accepted deliverable"
    CAPITAL_RETURN = "capital/interest return"


class SettlementMode(str, Enum):
    INDIVIDUAL = "individual charges"
    COHORT = "one cohort charge"


class BuyerDecision(str, Enum):
    UNKNOWN = "unknown"
    ACCEPTED = "accepted"
    DISPUTED = "disputed"


class FundsState(str, Enum):
    NOT_STARTED = "not-started"
    PENDING = "pending"
    AVAILABLE = "available"
    REVERSED = "reversed"


class MovementKind(str, Enum):
    CHARGE = "charge"
    REFUND = "refund"
    REVERSAL = "reversal"
    PAYOUT_BATCH = "payout-batch-parent"
    PAYOUT_ALLOCATION = "payout-allocation-child"


class CohortState(str, Enum):
    BELOW_THRESHOLD = "below-threshold"
    READY_TO_BILL = "ready-to-bill"
    EXPIRED_UNCOLLECTED = "expired-uncollected"


@dataclass(frozen=True, slots=True)
class CohortAssessment:
    state: CohortState
    units: int
    age_days: int
    billable_charge_count: int
    minimum_units: int
    maximum_age_days: int


@dataclass(frozen=True, slots=True)
class EconomicEvent:
    event_id: str
    fee: Money
    service_claimed: bool
    buyer_decision: BuyerDecision
    funds_state: FundsState = FundsState.NOT_STARTED
    provider_reference: str | None = None
    availability_evidence_id: str | None = None
    movement_kind: MovementKind = MovementKind.CHARGE
    related_event_id: str | None = None
    availability_evidence_amount: Money | None = None


@dataclass(frozen=True, slots=True)
class EventAssessment:
    accrued_amount: Money | _Unknown
    available_amount: Money
    cash_net_available: Money | _Unknown
    unique_events: int
    duplicate_deliveries: int
    unresolved_event_ids: tuple[str, ...]


def assess_cohort(units: int, minimum_units: int, age_days: int,
                  maximum_age_days: int) -> CohortAssessment:
    """Assess a threshold/expiry gate; READY_TO_BILL is not cash availability."""
    units = _valid_count(units, "units")
    minimum_units = _valid_count(minimum_units, "minimum_units")
    age_days = _valid_count(age_days, "age_days")
    maximum_age_days = _valid_count(maximum_age_days, "maximum_age_days")
    if minimum_units < 1 or maximum_age_days < 1:
        raise InvalidScenario("minimum_units and maximum_age_days must be positive")
    if age_days >= maximum_age_days:
        return CohortAssessment(CohortState.EXPIRED_UNCOLLECTED, units, age_days, 0,
                               minimum_units, maximum_age_days)
    if units >= minimum_units:
        return CohortAssessment(CohortState.READY_TO_BILL, units, age_days, 1,
                               minimum_units, maximum_age_days)
    return CohortAssessment(CohortState.BELOW_THRESHOLD, units, age_days, 0,
                            minimum_units, maximum_age_days)


def assess_events(events: Iterable[EconomicEvent]) -> EventAssessment:
    """Assess append-only synthetic event snapshots and linked money movements.

    Exact replays are ignored. A stable event_id may advance NOT_STARTED ->
    PENDING -> AVAILABLE for charges/refunds, or PENDING -> REVERSED for a
    reversal movement. Snapshot delivery order may differ; histories are
    normalized by this monotone state order and then validated. Refunds and reversals are separate, uniquely identified
    movements linked to an accepted charge. Per-movement evidence does not
    establish a reconciled account balance, so cash_net_available is
    deliberately UNKNOWN. Payout parent/batches and child allocations are
    explicitly unsupported and rejected before they can affect any total.
    """
    snapshots: dict[str, list[EconomicEvent]] = {}
    duplicate_deliveries = 0
    currency: str | None = None
    allowed_transitions = {
        FundsState.NOT_STARTED: {FundsState.PENDING, FundsState.AVAILABLE},
        FundsState.PENDING: {FundsState.AVAILABLE, FundsState.REVERSED},
    }

    for event in events:
        if not isinstance(event, EconomicEvent) or not isinstance(event.event_id, str) or not event.event_id.strip():
            raise InvalidScenario("Each event needs a non-empty stable event_id")
        if (not isinstance(event.service_claimed, bool)
                or not isinstance(event.buyer_decision, BuyerDecision)
                or not isinstance(event.funds_state, FundsState)
                or not isinstance(event.movement_kind, MovementKind)):
            raise InvalidScenario("Event claim, decision, funds state, and movement kind must use declared types")
        if event.movement_kind in (MovementKind.PAYOUT_BATCH, MovementKind.PAYOUT_ALLOCATION):
            raise InvalidScenario(
                "Payout parent/batch and child allocations are unsupported; no payout amount is counted"
            )
        if not isinstance(event.fee, Money) or event.fee.amount < 0:
            raise InvalidScenario("Event fee must be a non-negative Money amount")
        if currency is None:
            currency = event.fee.currency
        elif event.fee.currency != currency:
            raise CurrencyMismatch("Event ledger mixes currencies; no FX conversion")

        if event.movement_kind is MovementKind.CHARGE:
            if event.related_event_id is not None:
                raise InvalidScenario("A charge cannot link to another event")
            if event.buyer_decision is BuyerDecision.ACCEPTED and not event.service_claimed:
                raise InvalidScenario("Buyer cannot accept a service that was never claimed")
            if event.funds_state is FundsState.REVERSED:
                raise InvalidScenario("Represent a charge reversal as a linked REVERSAL movement")
        else:
            if (not isinstance(event.related_event_id, str) or not event.related_event_id.strip()
                    or event.related_event_id == event.event_id):
                raise InvalidScenario("Refunds and reversals need a different, non-empty related charge event_id")
            if event.service_claimed or event.buyer_decision is not BuyerDecision.UNKNOWN:
                raise InvalidScenario("Refund/reversal movements use service_claimed=False and buyer_decision=UNKNOWN")
            expected_state = (FundsState.AVAILABLE if event.movement_kind is MovementKind.REFUND
                              else FundsState.REVERSED)
            if event.funds_state is FundsState.REVERSED and event.movement_kind is not MovementKind.REVERSAL:
                raise InvalidScenario("Only a REVERSAL movement may use FundsState.REVERSED")
            if event.funds_state is FundsState.AVAILABLE and event.movement_kind is not MovementKind.REFUND:
                raise InvalidScenario("A REVERSAL movement must use FundsState.REVERSED when confirmed")
            if event.funds_state is not FundsState.NOT_STARTED and event.funds_state not in (
                    FundsState.PENDING, expected_state):
                raise InvalidScenario("Refund/reversal funds state does not match its movement kind")

        if event.provider_reference is not None and (
                not isinstance(event.provider_reference, str)
                or not event.provider_reference.strip()
                or event.provider_reference.strip() != event.provider_reference):
            raise InvalidScenario("Provider reference must be a non-empty normalized string")

        requires_evidence = (
            event.funds_state is FundsState.AVAILABLE
            or event.funds_state is FundsState.REVERSED
        )
        if requires_evidence:
            if event.movement_kind is MovementKind.CHARGE and event.buyer_decision is not BuyerDecision.ACCEPTED:
                raise InvalidScenario("Available charge funds require buyer acceptance in this fixture")
            if (not event.provider_reference or not event.availability_evidence_id
                    or not isinstance(event.availability_evidence_id, str)
                    or not event.availability_evidence_id.strip()
                    or event.availability_evidence_id.strip() != event.availability_evidence_id):
                raise InvalidScenario("Confirmed funds movement requires provider reference and evidence id")
            if not isinstance(event.availability_evidence_amount, Money):
                raise InvalidScenario("Availability evidence must state the movement amount and currency")
            if event.availability_evidence_amount != event.fee:
                raise InvalidScenario("Availability evidence amount/currency must match the movement")
        elif event.availability_evidence_id is not None or event.availability_evidence_amount is not None:
            raise InvalidScenario("Unconfirmed movements cannot carry availability evidence")

        history = snapshots.setdefault(event.event_id, [])
        if event in history:
            duplicate_deliveries += 1
            continue
        history.append(event)

    state_order = {
        FundsState.NOT_STARTED: 0,
        FundsState.PENDING: 1,
        FundsState.AVAILABLE: 2,
        FundsState.REVERSED: 2,
    }
    for history in snapshots.values():
        history.sort(key=lambda snapshot: state_order[snapshot.funds_state])
        for prior, event in zip(history, history[1:]):
            immutable_prior = (prior.fee, prior.service_claimed, prior.buyer_decision,
                               prior.movement_kind, prior.related_event_id)
            immutable_new = (event.fee, event.service_claimed, event.buyer_decision,
                             event.movement_kind, event.related_event_id)
            if immutable_new != immutable_prior:
                raise InvalidScenario("Conflicting payload for an existing event_id")
            if (prior.provider_reference is not None and event.provider_reference != prior.provider_reference):
                raise InvalidScenario("Provider reference cannot change within an event history")
            if (prior.availability_evidence_id is not None
                    and (event.availability_evidence_id != prior.availability_evidence_id
                         or event.availability_evidence_amount != prior.availability_evidence_amount)):
                raise InvalidScenario("Availability evidence cannot change within an event history")
            if event.funds_state not in allowed_transitions.get(prior.funds_state, set()):
                raise InvalidScenario("Invalid or non-monotonic append-only funds-state transition")
            if prior.provider_reference is not None and event.provider_reference is None:
                raise InvalidScenario("Provider reference cannot be removed from an event history")
            if prior.availability_evidence_id is not None and event.availability_evidence_id is None:
                raise InvalidScenario("Availability evidence cannot be removed from an event history")

    if currency is None:
        currency = "UNKNOWN"
    latest = {event_id: history[-1] for event_id, history in snapshots.items()}

    provider_refs: dict[str, str] = {}
    evidence_ids: dict[str, str] = {}
    for event_id, history in snapshots.items():
        for snapshot in history:
            ref = snapshot.provider_reference
            if ref is not None:
                other_event = provider_refs.setdefault(ref, event_id)
                if other_event != event_id:
                    raise InvalidScenario("Provider reference is reused by distinct movements")
            evidence_id = snapshot.availability_evidence_id
            if evidence_id is not None:
                other_event = evidence_ids.setdefault(evidence_id, event_id)
                if other_event != event_id:
                    raise InvalidScenario("Availability evidence id is reused by distinct movements")

    # Resolve links after collecting the whole append-only input; input order
    # may differ, but the final charge and adjustment relationship must be clear.
    adjustments_by_charge: dict[str, Decimal] = {}
    for event_id, event in latest.items():
        if event.movement_kind is MovementKind.CHARGE:
            continue
        charge = latest.get(event.related_event_id or "")
        if charge is None or charge.movement_kind is not MovementKind.CHARGE:
            raise InvalidScenario("Refund/reversal must link to an existing charge movement")
        if charge.buyer_decision is not BuyerDecision.ACCEPTED:
            raise InvalidScenario("Refund/reversal can only link to an accepted charge")
        if charge.fee.currency != event.fee.currency:
            raise CurrencyMismatch("Linked charge and refund/reversal currencies must match")
        if (event.funds_state in (FundsState.AVAILABLE, FundsState.REVERSED)
                and charge.funds_state is not FundsState.AVAILABLE):
            raise InvalidScenario("Confirmed refund/reversal requires its linked charge to be available")
        prior_adjusted = adjustments_by_charge.get(event.related_event_id or "", Decimal("0"))
        adjusted = prior_adjusted + event.fee.amount
        if adjusted > charge.fee.amount:
            raise InvalidScenario("Cumulative linked refunds/reversals cannot exceed the original charge")
        adjustments_by_charge[event.related_event_id or ""] = adjusted

    accrued = Money.zero(currency) if currency != "UNKNOWN" else UNKNOWN
    available = Money.zero(currency) if currency != "UNKNOWN" else UNKNOWN
    unresolved: list[str] = []
    for event_id, event in latest.items():
        if event.movement_kind is MovementKind.CHARGE:
            if event.buyer_decision is BuyerDecision.UNKNOWN or event.buyer_decision is BuyerDecision.DISPUTED:
                unresolved.append(event_id)
                continue
            accrued = accrued + event.fee
            if event.funds_state is FundsState.AVAILABLE:
                available = available + event.fee
        else:
            if event.funds_state in (FundsState.NOT_STARTED, FundsState.PENDING):
                unresolved.append(event_id)
            elif (event.movement_kind is MovementKind.REFUND
                  and event.funds_state is FundsState.AVAILABLE):
                accrued = accrued - event.fee
                available = available - event.fee
            elif (event.movement_kind is MovementKind.REVERSAL
                  and event.funds_state is FundsState.REVERSED):
                accrued = accrued - event.fee
                available = available - event.fee

    accrued_result: Money | _Unknown = UNKNOWN if unresolved else accrued
    if available is UNKNOWN:
        available = Money.zero("UNKNOWN")
    return EventAssessment(
        accrued_result, available, UNKNOWN, len(latest), duplicate_deliveries,
        tuple(sorted(unresolved)),
    )


@dataclass(frozen=True, slots=True)
class RevenuePlan:
    model: PricingModel
    currency: str
    activity_units: int
    accrual_lines: tuple[Money, ...] | _Unknown
    linear_unit_revenue: Money | _Unknown | _NotLinear
    assumption: str
    capital_exposure: Money | _Unknown = UNKNOWN
    payment_volume_total: Money | _Unknown = UNKNOWN
    payment_volume_per_activity_unit: Money | _Unknown = UNKNOWN
    activity_event_ids: tuple[str, ...] | _Unknown = UNKNOWN

    @property
    def gross_revenue(self) -> Money | _Unknown:
        if self.accrual_lines is UNKNOWN:
            return UNKNOWN
        total = Money.zero(self.currency)
        for line in self.accrual_lines:
            total = total + line
        return total

    @property
    def chargeable_lines(self) -> tuple[Money, ...] | _Unknown:
        if self.accrual_lines is UNKNOWN:
            return UNKNOWN
        return tuple(line for line in self.accrual_lines if line.amount > 0)


def per_event_fee(fee: Money | _Unknown, units: int, *, activity_units: int | None = None) -> RevenuePlan:
    units = _valid_count(units, "units")
    activity_units = units if activity_units is None else _valid_count(activity_units, "activity_units")
    if activity_units < units:
        raise InvalidScenario("activity_units cannot be less than billable units")
    if fee is UNKNOWN:
        return RevenuePlan(PricingModel.PER_EVENT, "UNKNOWN", activity_units, UNKNOWN, UNKNOWN,
                           "Fee per event is UNKNOWN")
    if fee.amount < 0:
        raise InvalidScenario("Per-event fee cannot be negative")
    return RevenuePlan(PricingModel.PER_EVENT, fee.currency, activity_units,
                       tuple(fee for _ in range(units)), fee,
                       "Each unit is billed at the explicitly supplied hypothetical fee",
                       payment_volume_total=fee * Decimal(units),
                       payment_volume_per_activity_unit=fee)


def event_revenue_plan(events: Iterable[EconomicEvent]) -> tuple[RevenuePlan, EventAssessment]:
    """Build a synthetic net-accrual plan; unresolved claims/adjustments block it."""
    events = tuple(events)
    assessment = assess_events(events)
    if not events:
        return RevenuePlan(PricingModel.PER_EVENT, "UNKNOWN", 0, (), UNKNOWN,
                           "No events supplied; future unit revenue remains UNKNOWN"), assessment
    currency = events[0].fee.currency
    histories: dict[str, list[EconomicEvent]] = {}
    for event in events:
        history = histories.setdefault(event.event_id, [])
        if event not in history:
            history.append(event)
    latest = {event_id: history[-1] for event_id, history in histories.items()}
    activities = sum(event.movement_kind is MovementKind.CHARGE for event in latest.values())
    if assessment.accrued_amount is UNKNOWN:
        lines: tuple[Money, ...] | _Unknown = UNKNOWN
        unit_revenue: Money | _Unknown | _NotLinear = UNKNOWN
        charge_volume: Money | _Unknown = UNKNOWN
    else:
        net_lines: list[Money] = []
        charge_volume = Money.zero(currency)
        for event in latest.values():
            if event.movement_kind is MovementKind.CHARGE:
                if event.buyer_decision is BuyerDecision.ACCEPTED:
                    net_lines.append(event.fee)
                    charge_volume = charge_volume + event.fee
            elif (event.movement_kind is MovementKind.REFUND
                  and event.funds_state is FundsState.AVAILABLE):
                net_lines.append(Money(-event.fee.amount, currency))
            elif (event.movement_kind is MovementKind.REVERSAL
                  and event.funds_state is FundsState.REVERSED):
                net_lines.append(Money(-event.fee.amount, currency))
        lines = tuple(net_lines)
        # Future acceptance/charge rates are not inferred from a tiny fixture.
        unit_revenue = UNKNOWN
    plan = RevenuePlan(
        PricingModel.PER_EVENT, currency, activities, lines, unit_revenue,
        "SIMULATION: accepted charges less confirmed linked refunds/reversals; future acceptance rate UNKNOWN",
        payment_volume_total=charge_volume,
        activity_event_ids=tuple(sorted(
            event_id for event_id, event in latest.items()
            if event.movement_kind is MovementKind.CHARGE
        )),
    )
    return plan, assessment


def subscription_quota(
    base_fee: Money | _Unknown,
    included_units: int | _Unknown,
    overage_fee: Money | _Unknown,
    used_units: int,
) -> RevenuePlan:
    used_units = _valid_count(used_units, "used_units")
    if base_fee is UNKNOWN or included_units is UNKNOWN or overage_fee is UNKNOWN:
        return RevenuePlan(PricingModel.SUBSCRIPTION, "UNKNOWN", used_units, UNKNOWN, NOT_LINEAR,
                           "Subscription base, quota, or overage price is UNKNOWN")
    included_units = _valid_count(included_units, "included_units")
    if base_fee.currency != overage_fee.currency:
        raise CurrencyMismatch("Subscription base and overage must share a currency")
    if base_fee.amount < 0 or overage_fee.amount < 0:
        raise InvalidScenario("Subscription and overage fees cannot be negative")
    lines = (base_fee,) + tuple(overage_fee for _ in range(max(0, used_units - included_units)))
    return RevenuePlan(PricingModel.SUBSCRIPTION, base_fee.currency, used_units, lines, NOT_LINEAR,
                       "Base fee plus overage; break-even is piecewise because of the quota")


def gain_share(
    baseline_per_unit: Money | _Unknown,
    observed_per_unit: Money | _Unknown,
    share_rate: Decimal | _Unknown,
    units: int,
    *,
    baseline_frozen: bool | _Unknown,
    comparable: bool | _Unknown,
) -> RevenuePlan:
    units = _valid_count(units, "units")
    if baseline_frozen is not True or comparable is not True:
        return RevenuePlan(PricingModel.GAIN_SHARE, "UNKNOWN", units, UNKNOWN, UNKNOWN,
                           "Baseline must be frozen before outcomes and periods/mix comparable")
    if baseline_per_unit is UNKNOWN or observed_per_unit is UNKNOWN or share_rate is UNKNOWN:
        return RevenuePlan(PricingModel.GAIN_SHARE, "UNKNOWN", units, UNKNOWN, UNKNOWN,
                           "Baseline, observation, or share rate is UNKNOWN")
    if baseline_per_unit.currency != observed_per_unit.currency:
        raise CurrencyMismatch("Gain-share baseline and observed value must share a currency")
    share_rate = _valid_rate(share_rate, "share_rate")
    uplift = max(Decimal("0"), observed_per_unit.amount - baseline_per_unit.amount)
    fee = Money(uplift * share_rate, baseline_per_unit.currency)
    return RevenuePlan(PricingModel.GAIN_SHARE, fee.currency, units,
                       tuple(fee for _ in range(units)), fee,
                       "Illustrative only: baseline frozen and comparable by explicit inputs")


def marketplace_commission(
    sale_value_per_unit: Money | _Unknown,
    commission_rate: Decimal | _Unknown,
    sales: int,
    *,
    payment_volume_per_unit: Money | _Unknown = UNKNOWN,
) -> RevenuePlan:
    sales = _valid_count(sales, "sales")
    if sale_value_per_unit is UNKNOWN or commission_rate is UNKNOWN:
        return RevenuePlan(PricingModel.MARKETPLACE, "UNKNOWN", sales, UNKNOWN, UNKNOWN,
                           "Sale value or commission rate is UNKNOWN")
    commission_rate = _valid_rate(commission_rate, "commission_rate")
    if sale_value_per_unit.amount < 0:
        raise InvalidScenario("Sale value cannot be negative")
    if payment_volume_per_unit is not UNKNOWN and payment_volume_per_unit.currency != sale_value_per_unit.currency:
        raise CurrencyMismatch("Marketplace payment volume and sale value must share a currency")
    if payment_volume_per_unit is not UNKNOWN and payment_volume_per_unit.amount < 0:
        raise InvalidScenario("Marketplace payment volume cannot be negative")
    if payment_volume_per_unit is UNKNOWN:
        payment_volume_per_unit = sale_value_per_unit
    fee = sale_value_per_unit * commission_rate
    return RevenuePlan(PricingModel.MARKETPLACE, fee.currency, sales,
                       tuple(fee for _ in range(sales)), fee,
                       "Assumes explicitly supplied sale value and payment-volume basis repeat for each synthetic sale",
                       payment_volume_total=(payment_volume_per_unit * Decimal(sales)
                                             if payment_volume_per_unit is not UNKNOWN else UNKNOWN),
                       payment_volume_per_activity_unit=payment_volume_per_unit)


def fixed_deliverable(
    fee_per_accepted: Money | _Unknown,
    accepted_units: int,
    work_units: int,
) -> RevenuePlan:
    accepted_units = _valid_count(accepted_units, "accepted_units")
    work_units = _valid_count(work_units, "work_units")
    if accepted_units > work_units:
        raise InvalidScenario("accepted_units cannot exceed work_units")
    if fee_per_accepted is UNKNOWN:
        return RevenuePlan(PricingModel.FIXED_DELIVERABLE, "UNKNOWN", work_units, UNKNOWN, UNKNOWN,
                           "Accepted-deliverable price is UNKNOWN")
    if fee_per_accepted.amount < 0:
        raise InvalidScenario("Fixed deliverable fee cannot be negative")
    linear: Money | _Unknown | _NotLinear
    if accepted_units == work_units:
        linear = fee_per_accepted
        assumption = "Known synthetic acceptances; threshold scales only if every future work unit is accepted"
    else:
        linear = UNKNOWN
        assumption = "Known synthetic acceptance count; future acceptance rate is UNKNOWN"
    return RevenuePlan(PricingModel.FIXED_DELIVERABLE, fee_per_accepted.currency, work_units,
                       tuple(fee_per_accepted for _ in range(accepted_units)), linear, assumption)


def capital_return(
    principal_at_risk: Money | _Unknown,
    realized_yield_per_period: Decimal | _Unknown,
    periods: int,
) -> RevenuePlan:
    """Model a supplied, hypothetical simple return; principal is exposure, not revenue."""
    periods = _valid_count(periods, "periods")
    if principal_at_risk is UNKNOWN or realized_yield_per_period is UNKNOWN:
        return RevenuePlan(PricingModel.CAPITAL_RETURN, "UNKNOWN", periods, UNKNOWN, UNKNOWN,
                           "Capital exposure or realized yield is UNKNOWN", UNKNOWN)
    if principal_at_risk.amount < 0:
        raise InvalidScenario("principal_at_risk cannot be negative")
    if not isinstance(realized_yield_per_period, Decimal) or not realized_yield_per_period.is_finite():
        raise InvalidScenario("realized_yield_per_period must be a finite Decimal")
    if realized_yield_per_period < 0:
        raise InvalidScenario("Negative capital returns must be represented as capital loss, not revenue")
    per_period = principal_at_risk * realized_yield_per_period
    return RevenuePlan(
        PricingModel.CAPITAL_RETURN,
        principal_at_risk.currency,
        periods,
        tuple(per_period for _ in range(periods)),
        per_period,
        "Simple return per period is a supplied hypothetical; principal is exposed, not revenue",
        principal_at_risk,
    )


@dataclass(frozen=True, slots=True)
class CostProfile:
    # Every field defaults to UNKNOWN. A zero is accepted only when explicitly supplied.
    payment_rate: Decimal | _Unknown = UNKNOWN
    fixed_per_charge: Money | _Unknown = UNKNOWN
    rail_variable_per_unit: Money | _Unknown = UNKNOWN
    c_ai_per_unit: Money | _Unknown = UNKNOWN
    infrastructure_per_unit: Money | _Unknown = UNKNOWN
    other_variable_per_unit: Money | _Unknown = UNKNOWN
    unpaid_loss_per_unit: Money | _Unknown = UNKNOWN
    refund_loss_per_unit: Money | _Unknown = UNKNOWN
    chargeback_loss_per_unit: Money | _Unknown = UNKNOWN
    fx_cost_per_cohort: Money | _Unknown = UNKNOWN
    other_fixed_per_cohort: Money | _Unknown = UNKNOWN
    deposit_topup_fee_per_operation: Money | _Unknown = UNKNOWN
    deposit_topup_operations: int | _Unknown = UNKNOWN
    refund_fee_per_operation: Money | _Unknown = UNKNOWN
    refund_operations: int | _Unknown = UNKNOWN
    capital_loss_per_period: Money | _Unknown = UNKNOWN
    capital_carry_cost_per_period: Money | _Unknown = UNKNOWN
    payout_fee_per_operation: Money | _Unknown = UNKNOWN
    payout_operations: int | _Unknown = UNKNOWN
    active_account_fee_per_period: Money | _Unknown = UNKNOWN
    active_accounts: int | _Unknown = UNKNOWN
    tax_per_unit: Money | _Unknown = UNKNOWN
    tax_fixed_per_period: Money | _Unknown = UNKNOWN


@dataclass(frozen=True, slots=True)
class EconomicResult:
    label: str
    model: str
    settlement: str
    currency: str
    activity_units: int
    charge_count: int | _Unknown
    gross_revenue: Money | _Unknown
    payment_volume: Money | _Unknown
    percentage_fee: Money | _Unknown
    fixed_payment_fees: Money | _Unknown
    payout_fees: Money | _Unknown
    active_account_cost: Money | _Unknown
    tax_variable: Money | _Unknown
    tax_fixed: Money | _Unknown
    rail_variable_cost: Money | _Unknown
    ai_cost: Money | _Unknown
    infrastructure_cost: Money | _Unknown
    other_variable_cost: Money | _Unknown
    unpaid_loss: Money | _Unknown
    refund_loss: Money | _Unknown
    chargeback_loss: Money | _Unknown
    capital_loss: Money | _Unknown
    capital_carry_cost: Money | _Unknown
    fx_cost: Money | _Unknown
    other_fixed_cost: Money | _Unknown
    deposit_topup_cost: Money | _Unknown
    refund_operation_cost: Money | _Unknown
    margin: Money | _Unknown
    margin_basis: str
    cash_net_available: Money | _Unknown
    break_even_units: int | str | _Unknown
    capital_exposure: Money | _Unknown
    unknown_fields: tuple[str, ...]
    note: str
    hypothetical_contractual_accrual: Money | _Unknown = UNKNOWN
    accrual_disposition: str = "UNKNOWN"
    billable_amount: Money | _Unknown = UNKNOWN
    invoice_status: str = "NOT_INVOICED"
    invoiced_amount: Money | _Unknown = UNKNOWN
    payment_initiated_status: str = "NOT_INITIATED"
    payment_initiated_amount: Money | _Unknown = UNKNOWN
    collection_status: str = "NO_COLLECTION_EVIDENCE"
    collected_amount: Money | _Unknown = UNKNOWN
    cohort_state: CohortState | None = None
    ai_attempt_count: int = 0
    ai_duplicate_deliveries: int = 0
    ai_attempt_conflicts: tuple[str, ...] = ()
    ai_no_call_event_ids: tuple[str, ...] = ()
    human_cost: Money | _Unknown = UNKNOWN
    human_minutes: Decimal | _Unknown = UNKNOWN
    human_review_attempts: int = 0
    human_review_conflicts: tuple[str, ...] = ()
    human_unique_cases: int = 0
    human_unique_alerts: int = 0
    human_unique_reviews: int = 0
    human_unique_segments: int = 0
    human_duplicate_deliveries: int = 0
    human_class_counts: tuple[tuple[str, int], ...] = ()
    human_unknown_cost_segment_ids: tuple[str, ...] = ()


def _known_money_cost(value: Money | _Unknown, currency: str, name: str) -> None:
    if value is not UNKNOWN:
        if not isinstance(value, Money):
            raise InvalidScenario(f"{name} must be Money or UNKNOWN")
        if currency != "UNKNOWN" and value.currency != currency:
            raise CurrencyMismatch(f"{name} is {value.currency}, scenario is {currency}; no FX conversion")
        if value.amount < 0:
            raise InvalidScenario(f"{name} is a cost and cannot be negative; model a refund/rebate separately")


def _cost_unknowns(costs: CostProfile) -> tuple[str, ...]:
    return tuple(name for name in CostProfile.__dataclass_fields__ if getattr(costs, name) is UNKNOWN)


def _charge_count(plan: RevenuePlan, mode: SettlementMode) -> int | _Unknown:
    lines = plan.chargeable_lines
    if lines is UNKNOWN:
        return UNKNOWN
    if not lines:
        return 0
    return len(lines) if mode is SettlementMode.INDIVIDUAL else 1


def _sum_known(values: Iterable[Money], currency: str) -> Money:
    total = Money.zero(currency)
    for item in values:
        total = total + item
    return total


def _known_total(value: Money | _Unknown, count: int, currency: str) -> Money | _Unknown:
    if value is UNKNOWN:
        return UNKNOWN
    _known_money_cost(value, currency, "cost")
    return value * Decimal(count)


def _validate_cost_profile(costs: CostProfile, currency: str) -> None:
    if not isinstance(costs, CostProfile):
        raise InvalidScenario("costs must be a CostProfile")
    for name in ("fixed_per_charge", "rail_variable_per_unit", "c_ai_per_unit",
                 "infrastructure_per_unit", "other_variable_per_unit", "unpaid_loss_per_unit",
                 "refund_loss_per_unit", "chargeback_loss_per_unit", "fx_cost_per_cohort",
                 "other_fixed_per_cohort", "deposit_topup_fee_per_operation",
                 "refund_fee_per_operation", "capital_loss_per_period",
                 "capital_carry_cost_per_period", "payout_fee_per_operation",
                 "active_account_fee_per_period", "tax_per_unit", "tax_fixed_per_period"):
        _known_money_cost(getattr(costs, name), currency, name)
    if costs.payment_rate is not UNKNOWN:
        _valid_rate(costs.payment_rate, "payment_rate")
    for name in ("deposit_topup_operations", "refund_operations", "payout_operations", "active_accounts"):
        value = getattr(costs, name)
        if value is not UNKNOWN:
            _valid_count(value, name)


def simulate(plan: RevenuePlan, costs: CostProfile, settlement: SettlementMode, *,
             cohort_assessment: CohortAssessment | None = None,
             ai_event_scope: tuple[str, ...] | None = None,
             ai_attempts: Iterable[Any] | None = None,
             ai_attempts_complete: bool = False,
             ai_no_call_event_ids: tuple[str, ...] = (),
             human_review_segments: Iterable[Any] | None = None) -> EconomicResult:
    if not isinstance(settlement, SettlementMode):
        raise InvalidScenario("settlement must be a SettlementMode")
    if settlement is SettlementMode.COHORT and cohort_assessment is None:
        raise InvalidScenario("SettlementMode.COHORT requires a cohort_assessment from assess_cohort")
    if settlement is SettlementMode.INDIVIDUAL and cohort_assessment is not None:
        raise InvalidScenario("cohort_assessment is only valid with SettlementMode.COHORT")
    if not isinstance(ai_attempts_complete, bool):
        raise InvalidScenario("ai_attempts_complete must be an explicit boolean")
    if ai_attempts_complete and ai_attempts is None:
        raise InvalidScenario("ai_attempts_complete requires an ai_attempts ledger")
    if (not isinstance(ai_no_call_event_ids, tuple)
            or any(not isinstance(item, str) or not item.strip() or item.strip() != item
                   for item in ai_no_call_event_ids)
            or len(set(ai_no_call_event_ids)) != len(ai_no_call_event_ids)):
        raise InvalidScenario("ai_no_call_event_ids must be unique normalized non-empty strings in a tuple")
    if ai_attempts is None and ai_no_call_event_ids:
        raise InvalidScenario("ai_no_call_event_ids requires an ai_attempts ledger")
    gross = plan.gross_revenue
    charges = _charge_count(plan, settlement)
    currency = plan.currency
    _validate_cost_profile(costs, currency)
    empty = UNKNOWN
    if cohort_assessment is not None:
        if not isinstance(cohort_assessment, CohortAssessment):
            raise InvalidScenario("cohort_assessment must be produced by assess_cohort")
        if cohort_assessment.units != plan.activity_units:
            raise InvalidScenario("Cohort units must match revenue-plan activity_units")
        expected = assess_cohort(
            cohort_assessment.units, cohort_assessment.minimum_units,
            cohort_assessment.age_days, cohort_assessment.maximum_age_days,
        )
        if expected != cohort_assessment:
            raise InvalidScenario("Cohort assessment does not match threshold/expiry rules")
        if cohort_assessment.state is not CohortState.READY_TO_BILL:
            charges = 0
        elif gross is UNKNOWN:
            charges = UNKNOWN
        else:
            # A threshold alone does not create a monetary charge when no
            # positive amount is billable (e.g. zero-fee or unaccepted work).
            charges = cohort_assessment.billable_charge_count if gross.amount > 0 else 0

    ai_assessment = None
    ai_coverage_complete = False
    ai_ledger_cost: Money | _Unknown = UNKNOWN
    if ai_attempts is not None:
        from rail_bench_economics import assess_ai_attempts
        attempts = tuple(ai_attempts)
        if ai_event_scope is not None:
            if not isinstance(ai_event_scope, tuple):
                raise InvalidScenario("ai_event_scope must be a tuple")
            if (any(not isinstance(item, str) or not item.strip() or item.strip() != item
                    for item in ai_event_scope)
                    or len(set(ai_event_scope)) != len(ai_event_scope)):
                raise InvalidScenario("ai_event_scope IDs must be unique normalized non-empty strings")
        if plan.activity_event_ids is not UNKNOWN:
            if (not isinstance(plan.activity_event_ids, tuple)
                    or len(plan.activity_event_ids) != plan.activity_units
                    or any(not isinstance(item, str) or not item.strip() or item.strip() != item
                           for item in plan.activity_event_ids)
                    or len(set(plan.activity_event_ids)) != len(plan.activity_event_ids)):
                raise InvalidScenario("Revenue plan activity_event_ids are malformed")
            expected_scope = set(plan.activity_event_ids)
            if ai_event_scope is not None and set(ai_event_scope) != expected_scope:
                raise InvalidScenario("ai_event_scope must match the event IDs carried by the revenue plan")
        else:
            if ai_event_scope is None:
                raise InvalidScenario("AI attempts require an explicit ai_event_scope for this revenue plan")
            if not isinstance(ai_event_scope, tuple) or len(ai_event_scope) != plan.activity_units:
                raise InvalidScenario("ai_event_scope must name each activity event exactly once")
            expected_scope = set(ai_event_scope)
        ai_assessment = assess_ai_attempts(attempts)
        if any(attempt.event_id not in expected_scope for attempt in attempts):
            raise InvalidScenario("AI attempt event_id is outside the revenue plan's declared activity scope")
        no_call_ids = set(ai_no_call_event_ids)
        if not no_call_ids.issubset(expected_scope):
            raise InvalidScenario("AI no-call event_id is outside the revenue plan's declared activity scope")
        attempt_event_ids = {attempt.event_id for attempt in attempts}
        if attempt_event_ids.intersection(no_call_ids):
            raise InvalidScenario("An AI event cannot be both attempted and declared no-call")
        ai_coverage_complete = (attempt_event_ids | no_call_ids) == expected_scope
        if ai_attempts_complete and ai_coverage_complete:
            if not attempts and no_call_ids == expected_scope:
                ai_ledger_cost = Money.zero(currency)
            else:
                ai_ledger_cost = ai_assessment.total_cost
        if costs.c_ai_per_unit is not UNKNOWN and costs.c_ai_per_unit.amount != 0:
            raise InvalidScenario(
                "Use either c_ai_per_unit or ai_attempts; non-zero aggregate and per-attempt AI costs cannot be combined"
            )
    elif ai_event_scope is not None:
        raise InvalidScenario("ai_event_scope requires ai_attempts")
    human_assessment = None
    if human_review_segments is not None:
        from rail_bench_economics import assess_human_reviews
        human_assessment = assess_human_reviews(human_review_segments)
    if gross is UNKNOWN or charges is UNKNOWN:
        early_ai_cost: Money | _Unknown = UNKNOWN
        if ai_assessment is not None:
            attempt_cost = ai_ledger_cost
            if ai_attempts_complete and ai_coverage_complete and attempt_cost is not UNKNOWN:
                if attempt_cost.currency != currency:
                    raise CurrencyMismatch("AI attempt costs and plan must share a currency")
                early_ai_cost = attempt_cost
        early_unknowns = ["revenue_plan", *_cost_unknowns(costs)]
        if ai_assessment is not None and ai_attempts_complete and ai_coverage_complete:
            early_unknowns = [name for name in early_unknowns if name != "c_ai_per_unit"]
        if ((cohort_assessment is not None
             and cohort_assessment.state is not CohortState.READY_TO_BILL)
                or (isinstance(plan.payment_volume_total, Money)
                    and plan.payment_volume_total.amount == 0)):
            early_unknowns = [name for name in early_unknowns if name != "payment_rate"]
        if ai_assessment is not None and (
                ai_assessment.unknown_attempt_ids or ai_assessment.conflicts):
            early_unknowns.append("ai_attempt_cost")
        if ai_assessment is not None and (
                not ai_attempts_complete or not ai_coverage_complete):
            early_unknowns.append("ai_attempt_coverage")
        if cohort_assessment is not None and cohort_assessment.state is CohortState.EXPIRED_UNCOLLECTED:
            early_unknowns.append("cohort_accrual_disposition")
        if human_assessment is not None and human_assessment.human_cost is UNKNOWN:
            early_unknowns.append("human_cost")
        return EconomicResult(
            label="SIMULATION", model=plan.model.value, settlement=settlement.value,
            currency=currency, activity_units=plan.activity_units, charge_count=charges,
            gross_revenue=gross, payment_volume=empty, percentage_fee=empty, fixed_payment_fees=empty,
            payout_fees=empty, active_account_cost=empty, tax_variable=empty, tax_fixed=empty,
            rail_variable_cost=empty, ai_cost=early_ai_cost, infrastructure_cost=empty,
            other_variable_cost=empty, unpaid_loss=empty, refund_loss=empty,
            chargeback_loss=empty, capital_loss=empty, capital_carry_cost=empty,
            fx_cost=empty, other_fixed_cost=empty,
            deposit_topup_cost=empty, refund_operation_cost=empty, margin=empty,
            margin_basis="accrual hypothétique net moins coûts modélisés; ne représente pas le cash",
            cash_net_available=UNKNOWN,
            break_even_units=empty, capital_exposure=plan.capital_exposure,
            unknown_fields=tuple(dict.fromkeys(early_unknowns)),
            note=plan.assumption,
            hypothetical_contractual_accrual=gross,
            accrual_disposition=("UNKNOWN" if cohort_assessment is not None
                                 and cohort_assessment.state is CohortState.EXPIRED_UNCOLLECTED
                                 else "SIMULATION_ONLY"),
            billable_amount=(Money.zero(currency) if cohort_assessment is not None
                             and cohort_assessment.state is not CohortState.READY_TO_BILL else UNKNOWN),
            invoice_status="NOT_INVOICED", invoiced_amount=Money.zero(currency),
            payment_initiated_status="NOT_INITIATED", payment_initiated_amount=Money.zero(currency),
            collection_status="NO_COLLECTION_EVIDENCE", collected_amount=UNKNOWN,
            cohort_state=cohort_assessment.state if cohort_assessment is not None else None,
            ai_attempt_count=ai_assessment.attempt_count if ai_assessment is not None else 0,
            ai_duplicate_deliveries=ai_assessment.duplicate_deliveries if ai_assessment is not None else 0,
            ai_attempt_conflicts=ai_assessment.conflicts if ai_assessment is not None else (),
            ai_no_call_event_ids=tuple(sorted(ai_no_call_event_ids)),
            human_cost=human_assessment.human_cost if human_assessment is not None else UNKNOWN,
            human_minutes=human_assessment.active_minutes if human_assessment is not None else UNKNOWN,
            human_review_attempts=human_assessment.attempt_count if human_assessment is not None else 0,
            human_review_conflicts=human_assessment.conflicts if human_assessment is not None else (),
            human_unique_cases=human_assessment.unique_cases if human_assessment is not None else 0,
            human_unique_alerts=human_assessment.unique_alerts if human_assessment is not None else 0,
            human_unique_reviews=human_assessment.unique_reviews if human_assessment is not None else 0,
            human_unique_segments=human_assessment.unique_segments if human_assessment is not None else 0,
            human_duplicate_deliveries=human_assessment.duplicate_deliveries if human_assessment is not None else 0,
            human_class_counts=human_assessment.class_counts if human_assessment is not None else (),
            human_unknown_cost_segment_ids=(human_assessment.unknown_cost_segment_ids
                                            if human_assessment is not None else ()),
        )

    unknowns = list(_cost_unknowns(costs))
    if ai_assessment is not None and ai_attempts_complete and ai_coverage_complete:
        # The caller attests that the detailed ledger is the complete AI cost
        # source, so the legacy aggregate field is superseded rather than missing.
        unknowns = [name for name in unknowns if name != "c_ai_per_unit"]
    payment_volume = plan.payment_volume_total
    if payment_volume is UNKNOWN and plan.model is not PricingModel.MARKETPLACE:
        # For ordinary plans, the billed revenue is the explicit processing basis.
        payment_volume = gross
    cohort_not_billable = (cohort_assessment is not None
                           and cohort_assessment.state is not CohortState.READY_TO_BILL)
    if cohort_not_billable:
        payment_volume = Money.zero(currency)
    if payment_volume is not UNKNOWN:
        if not isinstance(payment_volume, Money):
            raise InvalidScenario("payment_volume_total must be Money or UNKNOWN")
        if payment_volume.currency != currency:
            raise CurrencyMismatch("Payment volume and revenue must share a currency")
        if payment_volume.amount < 0:
            raise InvalidScenario("Payment volume cannot be negative")
    elif costs.payment_rate not in (UNKNOWN, Decimal("0")):
        unknowns.append("payment_volume_total")
    if cohort_not_billable or (payment_volume is not UNKNOWN and payment_volume.amount == 0):
        percentage = Money.zero(currency)
        # A percentage rate has no bearing on this scenario when its base is zero.
        unknowns = [name for name in unknowns if name != "payment_rate"]
    elif costs.payment_rate is UNKNOWN:
        percentage = UNKNOWN
    elif costs.payment_rate == 0:
        percentage = Money.zero(currency)
    else:
        percentage = payment_volume * costs.payment_rate if payment_volume is not UNKNOWN else UNKNOWN
    fixed_payment = (Money.zero(currency) if charges == 0 else
                     costs.fixed_per_charge * Decimal(charges)
                     if costs.fixed_per_charge is not UNKNOWN else UNKNOWN)
    payout_fees = UNKNOWN
    if costs.payout_fee_per_operation is not UNKNOWN and costs.payout_operations is not UNKNOWN:
        payout_fees = costs.payout_fee_per_operation * Decimal(costs.payout_operations)
    active_account_cost = UNKNOWN
    if costs.active_account_fee_per_period is not UNKNOWN and costs.active_accounts is not UNKNOWN:
        active_account_cost = costs.active_account_fee_per_period * Decimal(costs.active_accounts)

    def variable_total(field: str) -> Money | _Unknown:
        value = getattr(costs, field)
        return _known_total(value, plan.activity_units, currency)

    rail_cost = variable_total("rail_variable_per_unit")
    ai_cost = variable_total("c_ai_per_unit")
    if ai_assessment is not None:
        if not ai_attempts_complete or not ai_coverage_complete:
            ai_cost = UNKNOWN
            unknowns.append("ai_attempt_coverage")
            if ai_assessment.unknown_attempt_ids or ai_assessment.conflicts:
                unknowns.append("ai_attempt_cost")
        else:
            attempt_cost = ai_ledger_cost
            if attempt_cost is UNKNOWN:
                ai_cost = UNKNOWN
                if ai_assessment.unknown_attempt_ids or ai_assessment.conflicts or ai_assessment.attempt_count:
                    unknowns.append("ai_attempt_cost")
            elif attempt_cost.currency != currency:
                raise CurrencyMismatch("AI attempt costs and plan must share a currency")
            else:
                ai_cost = attempt_cost
    infra_cost = variable_total("infrastructure_per_unit")
    human_cost: Money | _Unknown = Money.zero(currency)
    if human_assessment is not None:
        human_cost = human_assessment.human_cost
        if human_cost is not UNKNOWN and human_cost.currency != currency:
            raise CurrencyMismatch("Human review costs and plan must share a currency")
        if human_cost is UNKNOWN:
            unknowns.append("human_cost")
    other_variable = variable_total("other_variable_per_unit")
    unpaid_loss = variable_total("unpaid_loss_per_unit")
    refund_loss = variable_total("refund_loss_per_unit")
    chargeback_loss = variable_total("chargeback_loss_per_unit")
    capital_loss = variable_total("capital_loss_per_period")
    capital_carry = variable_total("capital_carry_cost_per_period")
    tax_variable = variable_total("tax_per_unit")
    fx_cost = costs.fx_cost_per_cohort
    other_fixed = costs.other_fixed_per_cohort
    tax_fixed = costs.tax_fixed_per_period
    deposit_cost = UNKNOWN
    if costs.deposit_topup_fee_per_operation is not UNKNOWN and costs.deposit_topup_operations is not UNKNOWN:
        deposit_cost = costs.deposit_topup_fee_per_operation * Decimal(costs.deposit_topup_operations)
    refund_operation_cost = UNKNOWN
    if costs.refund_fee_per_operation is not UNKNOWN and costs.refund_operations is not UNKNOWN:
        refund_operation_cost = costs.refund_fee_per_operation * Decimal(costs.refund_operations)

    components = {
        "percentage_fee": percentage,
        "fixed_per_charge": fixed_payment,
        "payout_fee_and_count": payout_fees,
        "active_account_fee_and_count": active_account_cost,
        "tax_per_unit": tax_variable,
        "tax_fixed_per_period": tax_fixed,
        "rail_variable_per_unit": rail_cost,
        "c_AI_per_unit": ai_cost,
        "human_review_cost": human_cost,
        "infrastructure_per_unit": infra_cost,
        "other_variable_per_unit": other_variable,
        "unpaid_loss_per_unit": unpaid_loss,
        "refund_loss_per_unit": refund_loss,
        "chargeback_loss_per_unit": chargeback_loss,
        "capital_loss_per_period": capital_loss,
        "capital_carry_cost_per_period": capital_carry,
        "FX_cost": fx_cost,
        "other_fixed_per_cohort": other_fixed,
        "deposit_topup_fee_and_count": deposit_cost,
        "refund_fee_and_count": refund_operation_cost,
    }
    missing_components = tuple(name for name, value in components.items() if value is UNKNOWN)

    margin: Money | _Unknown = UNKNOWN
    if not missing_components:
        total_cost = _sum_known((
            percentage, fixed_payment, payout_fees, active_account_cost, tax_variable, tax_fixed,
            rail_cost, ai_cost, infra_cost, other_variable, unpaid_loss, refund_loss,
            human_cost, chargeback_loss, capital_loss, capital_carry, fx_cost, other_fixed,
            deposit_cost, refund_operation_cost,
        ), currency)
        margin = gross - total_cost
        if (cohort_assessment is not None
                and cohort_assessment.state is CohortState.EXPIRED_UNCOLLECTED):
            margin = UNKNOWN

    threshold: int | str | _Unknown
    volume_per_unit = plan.payment_volume_per_activity_unit
    if volume_per_unit is UNKNOWN and plan.model is not PricingModel.MARKETPLACE:
        volume_per_unit = plan.linear_unit_revenue if isinstance(plan.linear_unit_revenue, Money) else UNKNOWN
    if plan.linear_unit_revenue is UNKNOWN:
        threshold = UNKNOWN
    elif plan.linear_unit_revenue is NOT_LINEAR:
        threshold = "NOT_LINEAR"
    else:
        threshold = break_even_units(plan.linear_unit_revenue, costs, settlement,
                                     payment_volume_per_unit=volume_per_unit)
    if ai_assessment is not None or human_assessment is not None:
        # Attempt/review costs are fixture-specific, not a linear per-unit rate.
        threshold = UNKNOWN
    if (cohort_assessment is not None
            and cohort_assessment.state is CohortState.EXPIRED_UNCOLLECTED):
        unknowns.append("cohort_accrual_disposition")

    return EconomicResult(
        label="SIMULATION", model=plan.model.value, settlement=settlement.value,
        currency=currency, activity_units=plan.activity_units, charge_count=charges,
        gross_revenue=gross, payment_volume=payment_volume, percentage_fee=percentage,
        fixed_payment_fees=fixed_payment,
        payout_fees=payout_fees, active_account_cost=active_account_cost,
        tax_variable=tax_variable, tax_fixed=tax_fixed, rail_variable_cost=rail_cost,
        ai_cost=ai_cost, infrastructure_cost=infra_cost, other_variable_cost=other_variable,
        unpaid_loss=unpaid_loss, refund_loss=refund_loss, chargeback_loss=chargeback_loss,
        capital_loss=capital_loss, capital_carry_cost=capital_carry,
        fx_cost=fx_cost, other_fixed_cost=other_fixed, deposit_topup_cost=deposit_cost,
        refund_operation_cost=refund_operation_cost, margin=margin,
        margin_basis="accrual hypothétique net moins coûts modélisés; ne représente pas le cash",
        cash_net_available=UNKNOWN, break_even_units=threshold,
        capital_exposure=plan.capital_exposure, unknown_fields=tuple(sorted(set(unknowns))),
        note=plan.assumption,
        hypothetical_contractual_accrual=gross,
        accrual_disposition=("UNKNOWN" if cohort_assessment is not None
                             and cohort_assessment.state is CohortState.EXPIRED_UNCOLLECTED
                             else "SIMULATION_ONLY"),
        billable_amount=(gross if cohort_assessment is None
                         or cohort_assessment.state is CohortState.READY_TO_BILL
                         else Money.zero(currency)),
        invoice_status="NOT_INVOICED",
        invoiced_amount=Money.zero(currency),
        payment_initiated_status="NOT_INITIATED",
        payment_initiated_amount=Money.zero(currency),
        collection_status="NO_COLLECTION_EVIDENCE",
        collected_amount=UNKNOWN,
        cohort_state=cohort_assessment.state if cohort_assessment is not None else None,
        ai_attempt_count=ai_assessment.attempt_count if ai_assessment is not None else 0,
        ai_duplicate_deliveries=ai_assessment.duplicate_deliveries if ai_assessment is not None else 0,
        ai_attempt_conflicts=ai_assessment.conflicts if ai_assessment is not None else (),
        ai_no_call_event_ids=tuple(sorted(ai_no_call_event_ids)),
        human_cost=human_cost,
        human_minutes=human_assessment.active_minutes if human_assessment is not None else UNKNOWN,
        human_review_attempts=human_assessment.attempt_count if human_assessment is not None else 0,
        human_review_conflicts=human_assessment.conflicts if human_assessment is not None else (),
        human_unique_cases=human_assessment.unique_cases if human_assessment is not None else 0,
        human_unique_alerts=human_assessment.unique_alerts if human_assessment is not None else 0,
        human_unique_reviews=human_assessment.unique_reviews if human_assessment is not None else 0,
        human_unique_segments=human_assessment.unique_segments if human_assessment is not None else 0,
        human_duplicate_deliveries=human_assessment.duplicate_deliveries if human_assessment is not None else 0,
        human_class_counts=human_assessment.class_counts if human_assessment is not None else (),
        human_unknown_cost_segment_ids=(human_assessment.unknown_cost_segment_ids
                                        if human_assessment is not None else ()),
    )


def break_even_units(
    unit_revenue: Money | _Unknown,
    costs: CostProfile,
    settlement: SettlementMode,
    *,
    payment_volume_per_unit: Money | _Unknown | None = None,
) -> int | str | _Unknown:
    """Smallest positive integer volume for a linear plan; never maps UNKNOWN to zero."""
    if not isinstance(settlement, SettlementMode):
        raise InvalidScenario("settlement must be a SettlementMode")
    if unit_revenue is UNKNOWN:
        return UNKNOWN
    currency = unit_revenue.currency
    if payment_volume_per_unit is None:
        payment_volume_per_unit = unit_revenue
    if payment_volume_per_unit is UNKNOWN and costs.payment_rate not in (UNKNOWN, Decimal("0")):
        return UNKNOWN
    if payment_volume_per_unit is not UNKNOWN:
        if payment_volume_per_unit.currency != currency:
            raise CurrencyMismatch("Payment volume and unit revenue must share a currency")
        if payment_volume_per_unit.amount < 0:
            raise InvalidScenario("Payment volume per unit cannot be negative")
    money_fields = (
        "fixed_per_charge", "rail_variable_per_unit", "c_ai_per_unit", "infrastructure_per_unit",
        "other_variable_per_unit", "unpaid_loss_per_unit", "refund_loss_per_unit",
        "chargeback_loss_per_unit", "fx_cost_per_cohort", "other_fixed_per_cohort",
        "deposit_topup_fee_per_operation", "refund_fee_per_operation", "capital_loss_per_period",
        "capital_carry_cost_per_period", "payout_fee_per_operation",
        "active_account_fee_per_period", "tax_per_unit", "tax_fixed_per_period",
    )
    for name in money_fields:
        _known_money_cost(getattr(costs, name), currency, name)
    if costs.payment_rate is not UNKNOWN:
        _valid_rate(costs.payment_rate, "payment_rate")
    if any(getattr(costs, name) is UNKNOWN for name in CostProfile.__dataclass_fields__):
        return UNKNOWN
    for name in ("deposit_topup_operations", "refund_operations", "payout_operations", "active_accounts"):
        _valid_count(getattr(costs, name), name)

    p = costs.payment_rate
    fixed = costs.fixed_per_charge
    rail = costs.rail_variable_per_unit
    ai = costs.c_ai_per_unit
    infra = costs.infrastructure_per_unit
    other_var = costs.other_variable_per_unit
    unpaid = costs.unpaid_loss_per_unit
    refunds = costs.refund_loss_per_unit
    chargebacks = costs.chargeback_loss_per_unit
    capital_loss = costs.capital_loss_per_period
    capital_carry = costs.capital_carry_cost_per_period
    tax_unit = costs.tax_per_unit
    fx = costs.fx_cost_per_cohort
    other_fixed = costs.other_fixed_per_cohort
    tax_fixed = costs.tax_fixed_per_period
    deposit_total = costs.deposit_topup_fee_per_operation * Decimal(costs.deposit_topup_operations)
    refund_ops_total = costs.refund_fee_per_operation * Decimal(costs.refund_operations)
    payout_total = costs.payout_fee_per_operation * Decimal(costs.payout_operations)
    account_total = costs.active_account_fee_per_period * Decimal(costs.active_accounts)

    per_unit_cost = (rail + ai + infra + other_var + unpaid + refunds + chargebacks
                     + capital_loss + capital_carry + tax_unit)
    rate_base = Money.zero(currency) if p == 0 else payment_volume_per_unit
    contribution = unit_revenue - rate_base * p - per_unit_cost
    fixed_burden = other_fixed + fx + deposit_total + refund_ops_total + payout_total
    fixed_burden = fixed_burden + account_total + tax_fixed
    if settlement is SettlementMode.INDIVIDUAL:
        contribution = contribution - fixed
    else:
        fixed_burden = fixed_burden + fixed

    if contribution.amount <= 0:
        return "IMPOSSIBLE"
    if fixed_burden.amount < 0:
        raise InvalidScenario("Fixed burden cannot be negative")
    quotient = fixed_burden.amount / contribution.amount
    return int(quotient.to_integral_value(rounding=ROUND_FLOOR)) + 1


def _format(value: Any) -> str:
    if value is UNKNOWN:
        return "UNKNOWN"
    if isinstance(value, Money):
        return str(value)
    return str(value)


def run_demo() -> None:
    """Print deliberately illustrative scenarios; does not establish real income."""
    print("SIMULATION — paramètres illustratifs; aucune vente, disponibilité de fonds ou recette réelle n'est établie.")
    usd = "USD"
    zero = Money.zero(usd)
    stripe_costs = CostProfile(
        payment_rate=Decimal("0.029"), fixed_per_charge=Money.of("0.30", usd),
        rail_variable_per_unit=zero, c_ai_per_unit=UNKNOWN, infrastructure_per_unit=UNKNOWN,
        other_variable_per_unit=UNKNOWN, unpaid_loss_per_unit=UNKNOWN, refund_loss_per_unit=UNKNOWN,
        chargeback_loss_per_unit=UNKNOWN, fx_cost_per_cohort=UNKNOWN, other_fixed_per_cohort=UNKNOWN,
        deposit_topup_fee_per_operation=UNKNOWN, deposit_topup_operations=UNKNOWN,
        refund_fee_per_operation=UNKNOWN, refund_operations=UNKNOWN,
    )
    plans = (
        per_event_fee(Money.of("0.01", usd), 10),
        subscription_quota(Money.of("5.00", usd), 100, Money.of("0.05", usd), 120),
        gain_share(Money.of("1.00", usd), Money.of("1.10", usd), Decimal("0.20"), 10,
                   baseline_frozen=True, comparable=True),
        marketplace_commission(Money.of("2.00", usd), Decimal("0.05"), 20),
        fixed_deliverable(Money.of("15.00", usd), accepted_units=3, work_units=4),
    )
    for plan in plans:
        for settlement in (SettlementMode.INDIVIDUAL, SettlementMode.COHORT):
            cohort = (assess_cohort(plan.activity_units, 1, 0, 365)
                      if settlement is SettlementMode.COHORT else None)
            result = simulate(plan, stripe_costs, settlement, cohort_assessment=cohort)
            print(
                f"SIMULATION | {result.model} | {result.settlement} | {result.currency} | "
                f"units={result.activity_units} | charges={_format(result.charge_count)} | "
                f"gross_revenue={_format(result.gross_revenue)} | payment_volume={_format(result.payment_volume)} | "
                f"percent_fee={_format(result.percentage_fee)} | "
                f"fixed_fees={_format(result.fixed_payment_fees)} | payout_fees={_format(result.payout_fees)} | "
                f"active_accounts={_format(result.active_account_cost)} | tax={_format(result.tax_variable)}+{_format(result.tax_fixed)} | "
                f"rail={_format(result.rail_variable_cost)} | c_AI={_format(result.ai_cost)} | "
                f"infra={_format(result.infrastructure_cost)} | unpaid/refund/chargeback="
                f"{_format(result.unpaid_loss)}/{_format(result.refund_loss)}/{_format(result.chargeback_loss)} | "
                f"capital_loss/carry={_format(result.capital_loss)}/{_format(result.capital_carry_cost)} | "
                f"FX={_format(result.fx_cost)} | other_fixed={_format(result.other_fixed_cost)} | "
                f"margin={_format(result.margin)} | margin_basis={result.margin_basis} | "
                f"cash_net_available={_format(result.cash_net_available)} | "
                f"capital_exposure={_format(result.capital_exposure)} | "
                f"break_even={_format(result.break_even_units)} | unknown={','.join(result.unknown_fields) or 'none'}"
            )
    capital_plan = capital_return(Money.of("100", usd), Decimal("0.02"), periods=3)
    capital_result = simulate(
        capital_plan, CostProfile(), SettlementMode.COHORT,
        cohort_assessment=assess_cohort(capital_plan.activity_units, 1, 0, 365),
    )
    print(
        f"SIMULATION | {capital_result.model} | {capital_result.currency} | "
        f"hypothetical_yield_gross={_format(capital_result.gross_revenue)} | "
        f"principal_exposure={_format(capital_result.capital_exposure)} | "
        f"capital_loss={_format(capital_result.capital_loss)} | "
        f"capital_carry_cost={_format(capital_result.capital_carry_cost)} | "
        f"margin={_format(capital_result.margin)} | margin_basis={capital_result.margin_basis} | "
        f"cash_net_available={_format(capital_result.cash_net_available)} | "
        f"break_even={_format(capital_result.break_even_units)} | "
        f"unknown={','.join(capital_result.unknown_fields) or 'none'}"
    )
    x402_costs = CostProfile(
        payment_rate=Decimal("0"), fixed_per_charge=zero,
        rail_variable_per_unit=Money.of("0.0001", usd), c_ai_per_unit=UNKNOWN,
        infrastructure_per_unit=UNKNOWN, other_variable_per_unit=UNKNOWN,
        unpaid_loss_per_unit=UNKNOWN, refund_loss_per_unit=UNKNOWN, chargeback_loss_per_unit=UNKNOWN,
        fx_cost_per_cohort=UNKNOWN, other_fixed_per_cohort=UNKNOWN,
        deposit_topup_fee_per_operation=Money.of("0.001", usd), deposit_topup_operations=1,
        refund_fee_per_operation=Money.of("0.001", usd), refund_operations=1,
    )
    x402_plan = per_event_fee(Money.of("0.01", usd), 100)
    x402 = simulate(x402_plan, x402_costs, SettlementMode.COHORT,
                    cohort_assessment=assess_cohort(x402_plan.activity_units, 1, 0, 365))
    print(
        f"SIMULATION | x402 batch-voucher fee schedule | {x402.settlement} | USD-quote-only | "
        f"gross={_format(x402.gross_revenue)} | voucher_cost={_format(x402.rail_variable_cost)} | "
        f"deposit_topup={_format(x402.deposit_topup_cost)} | refund_operation={_format(x402.refund_operation_cost)} | "
        f"margin={_format(x402.margin)} | margin_basis={x402.margin_basis} | "
        f"cash_net_available={_format(x402.cash_net_available)} | "
        f"break_even={_format(x402.break_even_units)} | "
        f"unknown={','.join(x402.unknown_fields) or 'none'}"
    )


if __name__ == "__main__":
    run_demo()
