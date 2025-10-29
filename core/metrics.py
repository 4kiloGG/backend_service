from prometheus_client import Counter, Gauge, generate_latest, CONTENT_TYPE_LATEST
import time

# Counter for custom events, using a label for event type
custom_events = Counter('custom_events_total', 'Custom event counts', ['event'])

# Gauge for application uptime
app_uptime = Gauge('app_uptime_seconds', 'Application uptime in seconds')
_start_time = time.time()

def record_event(event_name: str, value: int | float = 1):
    """Increment the counter for a custom event."""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        # Ignore non-numeric increments; they likely indicate a misuse of the API.
        return
    if amount < 0:
        return
    custom_events.labels(event=event_name).inc(amount)

def update_uptime():
    app_uptime.set(time.time() - _start_time)

def prometheus_metrics():
    update_uptime()
    return generate_latest(), CONTENT_TYPE_LATEST

__all__ = ["record_event", "prometheus_metrics"]
