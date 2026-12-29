import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const OBJECT_PATH = '/io/github/marcio_goveia/IconFixer/Picker';
const DBUS_SCHEMA = `
<node>
  <interface name="io.github.marcio_goveia.IconFixer.Picker">
    <!-- Returns a JSON object, or an empty string when cancelled. -->
    <method name="PickWindow">
      <arg type="s" direction="in" name="hint"/>
      <arg type="s" direction="out" name="window"/>
    </method>
    <!-- Makes the shell match a window to its application again. -->
    <method name="Refresh">
      <arg type="t" direction="in" name="id"/>
      <arg type="s" direction="out" name="window"/>
    </method>
  </interface>
</node>`;

const PICKABLE_TYPES = [
    Meta.WindowType.NORMAL,
    Meta.WindowType.DIALOG,
    Meta.WindowType.MODAL_DIALOG,
    Meta.WindowType.UTILITY,
];

function describeWindow(window) {
    const app = Shell.WindowTracker.get_default().get_window_app(window);
    // Mutter describes X11 windows by their XID ("0x1c00007").
    const description = window.get_description() ?? '';
    return JSON.stringify({
        id: window.get_id(),
        title: window.get_title(),
        wm_class: window.get_wm_class(),
        wm_class_instance: window.get_wm_class_instance(),
        gtk_application_id: window.get_gtk_application_id(),
        sandboxed_app_id: window.get_sandboxed_app_id(),
        pid: window.get_pid(),
        xid: /^0x[0-9a-f]+/.exec(description)?.[0] ?? null,
        app_id: app && !app.is_window_backed() ? app.get_id() : null,
    });
}

function windowAt(x, y) {
    const actors = global.get_window_actors().reverse();
    for (const actor of actors) {
        const window = actor.meta_window;
        if (!actor.visible || !window || window.minimized ||
            !PICKABLE_TYPES.includes(window.get_window_type()))
            continue;
        const rect = window.get_frame_rect();
        if (x >= rect.x && x < rect.x + rect.width &&
            y >= rect.y && y < rect.y + rect.height)
            return window;
    }
    return null;
}

class WindowPicker {
    constructor(hint, onDone) {
        this._onDone = onDone;

        this._overlay = new St.Widget({reactive: true, can_focus: true});
        this._overlay.add_constraint(new Clutter.BindConstraint({
            source: global.stage,
            coordinate: Clutter.BindCoordinate.ALL,
        }));
        this._highlight = new St.Widget({
            visible: false,
            style: 'border: 4px solid #3584e4; border-radius: 12px;' +
                'background-color: rgba(53, 132, 228, 0.25);',
        });
        this._label = new St.Label({
            text: hint,
            style: 'background-color: rgba(0, 0, 0, 0.85); color: white;' +
                'padding: 12px 22px; border-radius: 24px; font-weight: bold;',
        });
        this._overlay.add_child(this._highlight);
        this._overlay.add_child(this._label);
        Main.uiGroup.add_child(this._overlay);

        const monitor = Main.layoutManager.currentMonitor;
        const [, width] = this._label.get_preferred_width(-1);
        this._label.set_position(
            Math.round(monitor.x + (monitor.width - width) / 2), monitor.y + 60);

        this._overlay.connect('motion-event', (_a, event) => {
            this._update(...event.get_coords());
            return Clutter.EVENT_STOP;
        });
        // React on release, so the click never reaches the window below.
        this._overlay.connect('button-press-event', () => Clutter.EVENT_STOP);
        this._overlay.connect('button-release-event', (_a, event) => {
            if (event.get_button() === Clutter.BUTTON_PRIMARY)
                this._choose(...event.get_coords());
            else
                this.finish(null);
            return Clutter.EVENT_STOP;
        });
        this._overlay.connect('touch-event', (_a, event) => {
            if (event.type() === Clutter.EventType.TOUCH_END)
                this._choose(...event.get_coords());
            return Clutter.EVENT_STOP;
        });
        this._overlay.connect('key-press-event', (_a, event) => {
            if (event.get_key_symbol() === Clutter.KEY_Escape)
                this.finish(null);
            return Clutter.EVENT_STOP;
        });

        this._grab = Main.pushModal(this._overlay, {actionMode: Shell.ActionMode.POPUP});
        if (this._grab.get_seat_state() === Clutter.GrabState.NONE) {
            this.finish(null);
            return;
        }
        this._overlay.grab_key_focus();
        global.display.set_cursor(Meta.Cursor.CROSSHAIR);
        const [x, y] = global.get_pointer();
        this._update(x, y);
    }

    _update(x, y) {
        const window = windowAt(x, y);
        this._highlight.visible = window !== null;
        if (window) {
            const rect = window.get_frame_rect();
            this._highlight.set_position(rect.x, rect.y);
            this._highlight.set_size(rect.width, rect.height);
        }
    }

    _choose(x, y) {
        let window = windowAt(x, y);
        if (!window)
            return;
        while (window.get_transient_for())
            window = window.get_transient_for();
        this.finish(window);
    }

    finish(window) {
        const onDone = this._onDone;
        if (!onDone)
            return;
        this._onDone = null;
        global.display.set_cursor(Meta.Cursor.DEFAULT);
        if (this._grab)
            Main.popModal(this._grab);
        this._overlay.destroy();
        onDone(window ? describeWindow(window) : '');
    }
}

export default class IconFixerExtension extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(DBUS_SCHEMA, this);
        this._dbus.export(Gio.DBus.session, OBJECT_PATH);
    }

    disable() {
        this._picker?.finish(null);
        this._picker = null;
        this._dbus?.unexport();
        this._dbus = null;
    }

    PickWindowAsync([hint], invocation) {
        this._picker?.finish(null);
        Main.overview.hide();
        this._picker = new WindowPicker(hint, result => {
            this._picker = null;
            invocation.return_value(new GLib.Variant('(s)', [result]));
        });
    }

    Refresh(id) {
        const window = global.get_window_actors()
            .map(actor => actor.meta_window)
            .find(candidate => candidate?.get_id() === Number(id));
        if (!window)
            return '';
        // The window tracker looks the application up again on this signal.
        window.notify('wm-class');
        return describeWindow(window);
    }
}
