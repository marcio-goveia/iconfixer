"""Description of the picked window, as reported by GNOME Shell."""

import json
from dataclasses import dataclass


@dataclass
class WindowInfo:
    id: int = 0
    title: str = ""
    wm_class: str = ""
    wm_class_instance: str = ""
    gtk_application_id: str = ""
    sandboxed_app_id: str = ""
    pid: int = 0
    xid: str = ""
    # Desktop file GNOME Shell matched the window to, empty when none.
    app_id: str = ""
    # False when the source could not tell whether the shell found a match.
    app_id_known: bool = False

    @classmethod
    def from_json(cls, text: str) -> "WindowInfo | None":
        data = json.loads(text) if text else {}
        if not data:
            return None
        info = cls(app_id_known="app_id" in data)
        for name in (
            "id", "title", "wm_class", "wm_class_instance", "gtk_application_id",
            "sandboxed_app_id", "pid", "xid", "app_id",
        ):  # fmt: skip
            if data.get(name) is not None:
                setattr(info, name, data[name])
        return info
