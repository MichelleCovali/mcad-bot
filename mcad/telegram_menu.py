"""Private Telegram navigation. Only review cards carry publication controls."""
from .models import Subscriber
from .telegram_missed import awaiting_link

COMMANDS = (
    ("menu", "Open the MCAD keyboard"),
    ("missed", "Send missed events · submit a link"),
    ("latest", "View the latest published incident"),
    ("map", "Open the incident map"),
    ("subscribe", "Receive incident alerts"),
    ("unsubscribe", "Stop incident alerts"),
    ("id", "Show my Telegram ID"),
    ("help", "How to use MCAD"),
    ("cancel", "Cancel a link submission"),
)
LABELS = {
    "/latest": "📰 Latest incident", "/map": "🗺 Incident map",
    "/missed": "📎 Send missed events", "/cancel": "Cancel",
    "/subscribe": "🔔 Subscribe", "/unsubscribe": "🔕 Unsubscribe",
    "/help": "Help", "/id": "My ID",
}
BUTTON_COMMANDS = {label: name for name, label in LABELS.items()}


def private_keyboard(session, chat_id):
    waiting = awaiting_link(session, chat_id)
    subscriber = session.get(Subscriber, str(chat_id))
    alerts = "/unsubscribe" if subscriber and subscriber.active else "/subscribe"
    rows = (("/cancel",),) if waiting else (
        ("/latest", "/map"), ("/missed",), (alerts, "/id", "/help"),
    )
    return {
        "keyboard": [[{"text": LABELS[key], **({"style": "primary"} if key == "/missed" else {})}
                      for key in row] for row in rows],
        "resize_keyboard": True, "is_persistent": True,
        "input_field_placeholder": "Paste one public article link" if waiting else "Choose an MCAD action",
    }
