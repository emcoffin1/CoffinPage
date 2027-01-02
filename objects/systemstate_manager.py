from imports import ui, psutil
from config import local_time

class SystemState:

    """
    Uses the putils linux library to display current server information
    """
    def __init__(self):
        self.poll = None

    async def collect_system_metrics(self):
        """
        Polls all system health information
        """
        polltime = local_time()

        cpu = psutil.cpu_percent()
        cores = psutil.cpu_percent(percpu=True)[:4]
        ram = psutil.virtual_memory()

        network = psutil.net_io_counters()
        disk = psutil.disk_io_counters()
        freq = psutil.cpu_freq()
        disk_usg = psutil.disk_usage("/")
        
        temp = psutil.sensors_temperatures()

        # Reformat the items
        # ------------------

        # TEMP
        cpu_sensor = temp.get("k10temp") or temp.get("cpu_thermal") or temp.get("coretemp")
        temp = cpu_sensor[0].current if cpu_sensor else None

        # NETWORK
        sent_value = getattr(network, "bytes_sent", None)
        recv_value = getattr(network, "bytes_recv", None)
        pack_sent_value = getattr(network, "packets_sent", None)
        pack_recv_value = getattr(network, "packets_recv", None)

        # DISK
        read_count_value = getattr(disk, "read_count", None)
        write_count_value = getattr(disk, "write_count", None)
        read_byte_value = getattr(disk, "read_bytes", None)
        write_byte_value = getattr(disk, "write_bytes", None)

        # FREQ
        freq = freq.current if freq else None

        # RAM
        ram = ram.percent


        new_poll = {
            "time": polltime,
            "network_byte_sent": sent_value,
            "network_byte_recv": recv_value,
            "network_pack_sent": pack_sent_value,
            "network_pack_recv": pack_recv_value,
            "disk_read_count": read_count_value,
            "disk_write_count": write_count_value,
            "disk_read_byte": read_byte_value,
            "disk_write_byte": write_byte_value 
        }
        

        # Peform calcs if the first pull has been performed
        display = {}
        if self.poll is not None:
            elapsed = (new_poll["time"] - self.poll["time"]).total_seconds()
            if elapsed > 0:
                display = {
                    key: (current - self.poll[key]) / elapsed
                    for key, current in new_poll.items()
                    if key != "time" and current is not None
                    and self.poll[key] is not None and current >= self.poll[key]
                }

        # Save for future calcs
        self.poll = new_poll

        # Add the other values to the computed dict
        extras = {
            "cpu_temp": temp,
            "cpu_util": cpu,
            "core_util": cores,
            "cpu_freq": freq,
            "ram": ram,
            "disk_usage": disk_usg.percent,
        }

        display |= extras

        return display

    @staticmethod
    def _format_rate(value):
        if value is None:
            return "—"
        for unit in ("B/s", "KiB/s", "MiB/s", "GiB/s"):
            if value < 1024 or unit == "GiB/s":
                return f"{value:.1f} {unit}"
            value /= 1024

    def render(self):
        """Build the system cards once and update their values in place."""
        def metric_card(title, icon, accent):
            card = ui.card().classes(
                "w-full gap-2 rounded-2xl border border-slate-700 bg-[#171717] p-3 text-white"
            )
            with card, ui.row().classes("items-center gap-2"):
                ui.icon(icon).classes(f"text-lg {accent}")
                ui.label(title).classes("text-sm font-medium text-slate-200")
            return card

        value_classes = "text-xl font-semibold tabular-nums"
        with metric_card("CPU utilization", "memory", "text-teal-300"):
            cpu = ui.label("—").classes(value_classes)
            cpu_bar = ui.linear_progress(show_value=False, color="teal-4").classes("w-full")
            with ui.element("div").classes("grid w-full grid-cols-4 gap-1"):
                cores = []
                for index in range(4):
                    with ui.column().classes("items-center gap-0 rounded-lg bg-slate-800/70 px-1 py-1"):
                        ui.label(f"Core {index + 1}").classes("text-xs text-slate-400")
                        cores.append(ui.label("—").classes("text-xs font-semibold tabular-nums"))

        with metric_card("CPU temperature", "device_thermostat", "text-amber-300"):
            temperature = ui.label("—").classes(value_classes)

        with metric_card("CPU frequency", "speed", "text-sky-300"):
            frequency = ui.label("—").classes(value_classes)

        with metric_card("RAM usage", "dns", "text-violet-300"):
            ram = ui.label("—").classes(value_classes)
            ram_bar = ui.linear_progress(show_value=False, color="deep-purple-4").classes("w-full")

        rate_labels = {}
        for title, icon, accent, fields in (
            ("Disk activity", "storage", "text-emerald-300",
             (("Read", "disk_read_byte", "disk_read_count", "ops/s"), ("Write", "disk_write_byte", "disk_write_count", "ops/s"))),
            ("Network traffic", "lan", "text-sky-300",
             (("Receive", "network_byte_recv", "network_pack_recv", "packets/s"), ("Send", "network_byte_sent", "network_pack_sent", "packets/s"))),
        ):
            with metric_card(title, icon, accent):
                with ui.element("div").classes("grid w-full grid-cols-2 gap-2"):
                    for label, byte_key, count_key, unit in fields:
                        with ui.column().classes("min-w-0 gap-0 rounded-lg bg-slate-800/70 p-2"):
                            ui.label(label).classes("text-xs text-slate-400")
                            speed = ui.label("—").classes("text-sm font-semibold tabular-nums")
                            count = ui.label().classes("text-xs tabular-nums text-slate-400")
                            rate_labels[byte_key] = (speed, count, count_key, unit)
                if title == "Disk activity":
                    disk_usage = ui.label().classes("text-xs text-slate-400")

        async def refresh():
            metrics = await self.collect_system_metrics()
            cpu.set_text(f'{metrics["cpu_util"]:.0f}%')
            cpu_bar.set_value(metrics["cpu_util"] / 100)
            for index, label in enumerate(cores):
                values = metrics["core_util"]
                label.set_text(f"{values[index]:.0f}%" if index < len(values) else "—")
            temp = metrics["cpu_temp"]
            temperature.set_text(f"{temp:.1f} °C" if temp is not None else "—")
            freq = metrics["cpu_freq"]
            frequency.set_text(f"{freq / 1000:.2f} GHz" if freq else "—")
            ram.set_text(f'{metrics["ram"]:.0f}%')
            ram_bar.set_value(metrics["ram"] / 100)
            disk_usage.set_text(f'Root filesystem · {metrics["disk_usage"]:.0f}% used')
            for byte_key, (speed, count, count_key, unit) in rate_labels.items():
                speed.set_text(self._format_rate(metrics.get(byte_key)))
                value = metrics.get(count_key)
                count.set_text(f"{value:.1f} {unit}" if value is not None else "")

        ui.timer(1, refresh)
