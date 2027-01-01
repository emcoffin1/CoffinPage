from imports import ui, IntEnum, uuid4, json, datetime
from config import NOTICE_PATH, local_time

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
    "time": Local ISO 8601 timestamp with UTC offset
    "severity": str (error, alert, etc)
    "message": str
    "acknowledged": bool
    }
    """
    def __init__(self):
        self.active_notifications = self._load_unacknowledged()

        self.SEVERITY_STYLES = {
            Severity.CRITICAL: ("bg-rose-500/15 text-rose-300", "dangerous"),
            Severity.ERROR: ("bg-red-500/15 text-red-300", "error"),
            Severity.WARNING: ("bg-amber-500/15 text-amber-300", "warning"),
            Severity.INFO: ("bg-sky-500/15 text-sky-300", "info"),
            Severity.SUCCESS: ("bg-emerald-500/15 text-emerald-300", "check_circle"),
        }





    def open_menu(self):
        """
        Opens the notification menu item
        """
        # Let Quasar open the popup without waiting for the server to echo its state.
        with ui.menu().props('dark anchor="top middle" self="bottom middle" :model-value=null').classes(
            'dashboard-notification-menu overflow-hidden rounded-2xl border border-teal-500/30 bg-slate-900 text-white shadow-xl'
        ) as menu:
            menu.props['offset'] = [0, 8]

            def unread_ids():
                # Compare IDs so a replacement notice is detected even if the count stays the same.
                return tuple(
                    notice['id'] for notice in self.active_notifications
                    if not notice.get('acknowledged', False)
                )

            rendered_ids = unread_ids()
            self.render_notices()

            def refresh_if_changed():
                nonlocal rendered_ids
                current_ids = unread_ids()
                if current_ids != rendered_ids:
                    rendered_ids = current_ids
                    self.render_notices.refresh()

            def refresh_while_open():
                # Refresh from the UI timer only while the menu is visible.
                if menu.value:
                    refresh_if_changed()

            # Catch up on open, then check for changes while the menu stays open.
            menu.on('show', refresh_if_changed)
            ui.timer(1.0, refresh_while_open)
            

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
                    ui.button(f'{unread_count} unread', color=None, on_click=self._acknowledge_all).props('flat dense no-caps').classes(
                        'rounded-full bg-teal-500/15 font-medium text-teal-200'
                    ).style(
                        'min-height: 0; padding: 0.25rem 0.625rem; font-size: 0.75rem; line-height: 1rem;'
                    )

            # Notifcation column drawer
            with ui.column().classes('notification-scroll w-full max-h-80 gap-2 overflow-y-auto p-3'):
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

                        # Severity, message, and time since
                        with ui.column().classes('min-w-0 flex-1 gap-1'):
                            ui.label(severity.name.title()).classes('text-xs font-medium text-slate-400')
                            if notice.get('message'):
                                ui.label(notice['message']).classes('break-words text-sm leading-snug text-slate-200')
                            age_label = ui.label(self._time_since_notice(notice['time'])).classes('break-words text-xs leading-snug text-slate-600 font-small')

                            ui.timer(
                                1.0,
                                lambda label=age_label, started=notice['time']: label.set_text(
                                    self._time_since_notice(started)
                                )
                            )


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
                        "time": local_time().isoformat(),
                        "severity": severity,
                        "message": message.title(),
                        "acknowledged": False
                    }

        self.active_notifications.append(new_notice)
        with open(NOTICE_PATH, "a", encoding="utf-8") as file:
            file.write(json.dumps(new_notice) + "\n")


    def _acknowledge_all(self):
        """
        Acknowledges all active notifications
        """
        for i in self.active_notifications:
            self.acknowledge_notification(i["id"])


    def acknowledge_notification(self, notification_id):
        """
        Allows for acknowledging notifications
        """

        with NOTICE_PATH.open(encoding="utf-8") as file:
            notices = [json.loads(line) for line in file if line.strip()]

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

    @property
    def worse_notice(self):
        """
        Determines the worst active notification and returns its color
        """

        values = max(
            (
                Severity(notice["severity"])
                for notice in self.active_notifications
                if not notice.get("acknowledged", False)
            ),
            default=Severity.INFO,
        )
        return self.SEVERITY_STYLES[values][0]
        

    def _load_unacknowledged(self):
        """
        Loads the unacknowledged notices from the jsonl
        Ensures user doesn't miss a notice due to restart
        """
        try:
            with NOTICE_PATH.open(encoding="utf-8") as file:
                notices = []
                for line in file:
                    if not line.strip():
                        continue
                    # Get the notice
                    notice = json.loads(line)
                    if not notice.get("acknowledged", False):
                        notice["severity"] = Severity(notice["severity"])
                        notices.append(notice)

                return notices
        except FileNotFoundError:
            return []


    def _time_since_notice(self, notice_time):
        # Older notices stored a monotonic number without a calendar timestamp.
        if not isinstance(notice_time, str):
            return "Age unavailable"
        try:
            created_at = datetime.fromisoformat(notice_time)
        except ValueError:
            return "Age unavailable"
        if created_at.tzinfo is None:
            return "Age unavailable"

        # Compare absolute instants so timezone changes do not affect elapsed time.
        delta = max(0, local_time().timestamp() - created_at.timestamp())

        if delta < 60:
            return f"{int(delta)}s"
        elif 60 <= delta < 3600:
            return f"{int(delta//60)}m"
        else:
            return f"{int(delta//3600)}hr"
