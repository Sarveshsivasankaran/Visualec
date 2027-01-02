from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Relay, RelayEvent
from .state import RuntimeState


def energy_kwh(power_watts: float, duration_seconds: float) -> float:
    return power_watts * duration_seconds / 3_600_000


class EnergyService:
    def __init__(self, settings: Settings, state: RuntimeState) -> None:
        self.settings = settings
        self.state = state

    def current_power(self) -> float:
        return round(sum(self.state.relay_wattages.get(relay_id, 0) for relay_id, on in self.state.relays.items() if on), 2)

    def summary(self, db: Session, since: datetime | None = None, *, buckets: int = 0) -> dict:
        now = datetime.now(timezone.utc)
        since = since or now - timedelta(days=1)
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)
        else:
            since = since.astimezone(timezone.utc)
        now = now.astimezone(timezone.utc)
        relays = db.scalars(select(Relay)).all()
        events = db.scalars(select(RelayEvent).where(
            RelayEvent.timestamp.between(since, now), RelayEvent.acknowledged.is_(True)
        ).order_by(RelayEvent.timestamp, RelayEvent.id)).all()
        wattages = {relay.id: relay.rated_wattage for relay in relays}
        initial = {}
        for relay in relays:
            previous = db.scalar(select(RelayEvent.new_state).where(
                RelayEvent.relay_id == relay.id, RelayEvent.timestamp < since, RelayEvent.acknowledged.is_(True)
            ).order_by(RelayEvent.timestamp.desc(), RelayEvent.id.desc()).limit(1))
            if previous is not None:
                initial[relay.id] = previous

        normalized_events = []
        for event in events:
            timestamp = event.timestamp
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            else:
                timestamp = timestamp.astimezone(timezone.utc)
            if timestamp >= since:
                normalized_events.append((timestamp, event))

        relay_event_ids = {event.relay_id for _, event in normalized_events}
        for relay in relays:
            if relay.id not in initial and relay.id not in relay_event_ids and relay.state:
                initial[relay.id] = True

        for _, event in normalized_events:
            if event.relay_id not in wattages or event.relay_id in initial:
                continue
            if event.previous_state is not None:
                initial[event.relay_id] = bool(event.previous_state)

        runtime = dict.fromkeys(wattages, 0.0)
        observed = dict.fromkeys(wattages, 0.0)
        timeline = []
        cursor = since
        index = 0
        saved_total = 0.0
        activations = 0
        for step in range(1, max(1, buckets) + 1):
            end = since + (now - since) * step / max(1, buckets)
            start = cursor
            consumed = reference = 0.0
            while cursor < end:
                event_record = normalized_events[index] if index < len(normalized_events) else None
                timestamp = end
                event = None
                if event_record is not None:
                    timestamp, event = event_record
                    if timestamp > end:
                        timestamp = end
                        event = None
                next_time = min(end, timestamp)
                seconds = (next_time - cursor).total_seconds()
                for relay_id, on in initial.items():
                    observed[relay_id] += seconds
                    reference += wattages[relay_id] * seconds
                    if on:
                        runtime[relay_id] += seconds
                        consumed += wattages[relay_id] * seconds
                cursor = next_time
                if event is not None:
                    if event.relay_id in wattages:
                        was_on = initial.get(event.relay_id)
                        if was_on is False and event.new_state:
                            activations += 1
                        elif was_on is None and event.new_state:
                            activations += 1
                        initial[event.relay_id] = event.new_state
                    index += 1
            duration = (end - start).total_seconds()
            if buckets and duration > 0:
                avoided = (reference - consumed) / 3_600_000
                saved_total += avoided
                timeline.append({
                    "timestamp": start.isoformat(),
                    "adaptive_watts": round(consumed / duration, 3) if reference else None,
                    "baseline_watts": round(reference / duration, 3) if reference else None,
                    "avoided_kwh": round(avoided, 6),
                    "cumulative_cost_saved": round(saved_total * self.settings.energy_tariff_per_kwh, 2),
                })
        actual = sum(energy_kwh(wattages[i], seconds) for i, seconds in runtime.items())
        baseline = sum(energy_kwh(wattages[i], seconds) for i, seconds in observed.items())
        saved = max(0, baseline - actual)
        return {
            "has_history": bool(initial),
            "timeline": timeline,
            "period_start": since.isoformat(),
            "current_power_watts": self.current_power(),
            "actual_energy_kwh": round(actual, 6),
            "baseline_energy_kwh": round(baseline, 6),
            "energy_saved_kwh": round(saved, 6),
            "cost_saved": round(saved * self.settings.energy_tariff_per_kwh, 2),
            "relay_activations": activations,
            "zone_usage": [
                {"relay_id": relay.id, "name": relay.name, "runtime_seconds": round(runtime[relay.id], 1),
                 "energy_kwh": round(energy_kwh(relay.rated_wattage, runtime[relay.id]), 6),
                 "baseline_kwh": round(energy_kwh(relay.rated_wattage, observed[relay.id]), 6)}
                for relay in relays
            ],
        }
