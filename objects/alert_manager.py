from imports import ui, IntEnum, uuid4, time, json
from config import NOTICE_PATH

class Severity(IntEnum):
    SUCCESS = 15
    INFO = 20
    WARNING = 30
    ERROR = 40
    CRITICAL = 50

class AlertManager:
    """
    Goals of the alert manager,
    provide an interface for users to track errors they may have missed.

    Will provide persistent notifications until read, and will additionally save to a file.
    If there are unread notifications, a red exclamation will be present on the button
    Notification item:
    {
    "id": uuid4(?)
    "time": monotonic
    "severity": str (error, alert, etc)
    "message": str
    "acknowledged": bool
    }
    """
    def __init__(self):
        self.active_notifications = None

        self.SEVERITY_STYLES = {
            Severity.CRITICAL: ("bg-rose-500/15 text-rose-300", "dangerous"),
            Severity.ERROR: ("bg-red-500/15 text-red-300", "error"),
            Severity.WARNING: ("bg-amber-500/15 text-amber-300", "warning"),
            Severity.INFO: ("bg-sky-500/15 text-sky-300", "info"),
            Severity.SUCCESS: ("bg-emerald-500/15 text-emerald-300", "check_circle"),
        }

        self.active_notifications = [
            {
                "id": uuid4(),
                "time": time.monotonic(),
                "severity": Severity.WARNING,
                "message": "Test message, this has gone correct",
                "acknowledged": False
            }
        ]

    def open_menu(self):
        
        # Actual popup menu
        with ui.menu().props('dark anchor="top middle" self="bottom middle"').classes(
            'overflow-hidden rounded-2xl border border-teal-500/30 bg-slate-900 text-white shadow-xl'
        ) as menu:
            menu.props['offset'] = [0, 8]

            self.render_notices()

    @ui.refreshable
    def render_notices(self):
        notifications = [
            notice for notice in self.active_notifications
            if not notice.get("acknowledged", False)
        ]
        unread_count = len(notifications)

        # Primary wrapper
        with ui.column().classes('gap-0').style('width: min(22rem, calc(100vw - 2rem));'):

            # Banner
            with ui.row().classes('section-banner w-full items-center justify-between gap-2'):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('notifications').classes('text-xl')
                    ui.label('Notifications').classes('text-base font-semibold')
                if unread_count:
                    ui.label(f'{unread_count} unread').classes(
                        'rounded-full bg-teal-500/15 px-2.5 py-1 text-xs font-medium text-teal-200'
                    )

            # Notifcation column drawer
            with ui.column().classes('w-full max-h-80 gap-2 overflow-y-auto p-3'):
                if not notifications:
                    with ui.row().classes('w-full items-center gap-3 rounded-xl bg-slate-800/50 p-3'):
                        ui.icon('notifications_none').classes('text-xl text-slate-400')
                        ui.label('No notifications yet').classes('text-sm text-slate-300')

                for notice in notifications:
                    severity = notice['severity']
                    tone, icon = self.SEVERITY_STYLES.get(severity, ('bg-slate-700 text-slate-200', 'info'))
                    # Individual notice container
                    with ui.row().classes(
                        'w-full flex-nowrap items-start gap-3 rounded-xl border border-slate-700/70 '
                        'bg-slate-800/50 p-3'
                    ):
                        # Icon
                        with ui.element('div').classes(f'grid h-9 w-9 shrink-0 place-items-center rounded-xl {tone}'):
                            ui.icon(icon).classes('text-lg')

                        # Severity and message
                        with ui.column().classes('min-w-0 flex-1 gap-1'):
                            ui.label(severity.name.title()).classes('text-xs font-medium text-slate-400')
                            if notice.get('message'):
                                ui.label(notice['message']).classes('break-words text-sm leading-snug text-slate-200')

                        def acknowledge(event, notice_id):
                            if event.value:
                                self.acknowledge_notification(notice_id)
                                self.render_notices.refresh()


                        ui.checkbox(
                            on_change=lambda event, notice_id=notice["id"]: acknowledge(event, notice_id)
                        ).tooltip("Acknowledge")



    def add_notification(self, severity:Severity, message:str=None):
        """
        Add a notification to the list of notifications, then saves it to the persistent jsonl
        """
        new_notice = {
                        "id": str(uuid4()),
                        "time": time.monotonic(),
                        "severity": severity,
                        "message": message.title(),
                        "acknowledged": False
                    }

        self.active_notifications.append(new_notice)
        with open(NOTICE_PATH, "a", encoding="utf-8") as file:
            file.write(json.dumps(new_notice) + "\n")


    def acknowledge_notification(self, notification_id):
        """
        Allows for acknowledging notifications
        """

        with NOTICE_PATH.open(encoding="utf-8") as file:
            notices = [json.laods(line) for line in file if line.strip()]

        notice = next((n for n in notices if n["id"] == notification_id), None)
        if notice is None:
            return False

        notice['acknowledged'] = True

        # Replace original after full rewrite successds
        temp_path = NOTICE_PATH.with_suffix(".json.tmp")
        with temp_path.open("w", encoding="utf-8") as file:
            for record in notices:
                file.write(json.dumps(record) + '\n')

        temp_path.replace(NOTICE_PATH)

        for active in self.active_notifications:
            if active["id"] == notification_id:
                active["acknowledged"] = True
                return

        return True