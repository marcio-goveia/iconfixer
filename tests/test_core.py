import ast
import os
import re
import struct
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gio, GLib  # noqa: E402

from iconfixer import entries as desktop  # noqa: E402
from iconfixer import filetypes  # noqa: E402
from iconfixer.analysis import Analysis  # noqa: E402
from iconfixer.containers import largest_from_ico  # noqa: E402
from iconfixer.entries import Draft, Entry  # noqa: E402
from iconfixer.hostside import parse_net_wm_icon, parse_theme_directories  # noqa: E402
from iconfixer import i18n, icons  # noqa: E402
from iconfixer.process import Launch, Process, detect_launch  # noqa: E402
from iconfixer.window import WindowInfo  # noqa: E402


def entry(entry_id, **values):
    keys = GLib.KeyFile()
    values = {"Type": "Application", "Name": "Test", "Exec": "/bin/true"} | values
    for key, value in values.items():
        keys.set_string("Desktop Entry", key, value)
    return Entry(entry_id, Path("/usr/share/applications") / entry_id, keys)


class ExecTest(unittest.TestCase):
    def test_round_trip_through_glib(self):
        argv = ["/bin/true", "a b", 'q"uote', "back\\slash", "$HOME", "`x`", "100%", "it's", ""]
        draft = Draft("t.desktop", {"Name": "T", "Exec": desktop.quote_exec(argv)})
        keys = GLib.KeyFile()
        keys.load_from_bytes(GLib.Bytes.new(draft.render().encode()), 0)
        info = Gio.DesktopAppInfo.new_from_keyfile(keys)
        self.assertEqual(desktop.split_exec(info.get_commandline()), argv)

    def test_field_codes_are_dropped(self):
        self.assertEqual(desktop.split_exec("foo --x %U"), ["foo", "--x"])


class MatchTest(unittest.TestCase):
    def test_wrong_startup_class_is_found_by_program(self):
        wrong = entry("foo.desktop", Exec="/bin/ls %U", StartupWMClass="Wrong")
        window = WindowInfo(wm_class="Right", app_id_known=True)
        launch = Launch("native", ["/bin/ls"], "/bin/ls")
        self.assertIs(desktop.match_entry(window, launch, [entry("a.desktop"), wrong]), wrong)

    def test_browser_is_not_the_entry_of_its_web_app(self):
        browser = entry("browser.desktop", Exec="/bin/ls %U")
        launch = Launch("webapp", ["/bin/ls", "--app=http://x"], "/bin/ls")
        window = WindowInfo(wm_class="Browser-x")
        self.assertIsNone(desktop.match_entry(window, launch, [browser]))

    def test_same_interpreter_is_not_a_match(self):
        other = entry("other.desktop", Exec="/usr/bin/python3 /opt/other.py")
        launch = Launch("script", ["/usr/bin/python3", "/opt/mine.py"], "/opt/mine.py")
        self.assertIsNone(desktop.match_entry(WindowInfo(wm_class="Tk"), launch, [other]))

    def test_instance_used_when_class_is_taken(self):
        window = WindowInfo(wm_class="Brave", wm_class_instance="crx_abc")
        self.assertEqual(desktop.startup_class(window, [], None), "crx_abc")
        window = WindowInfo(wm_class="Taken", wm_class_instance="free")
        taken = [entry("x.desktop", StartupWMClass="Taken")]
        self.assertEqual(desktop.startup_class(window, taken, None), "free")


class FixTest(unittest.TestCase):
    def analysis(self, base, matched=False):
        window = WindowInfo(wm_class="Right")
        launch = Launch("native", ["/bin/ls", "-x"], "/bin/ls", "/srv/ls")
        return Analysis(window, launch, [base], base, None, "Detected", "Right", [], "", matched)

    def test_fixing_changes_only_icon_and_class(self):
        base = entry("foo.desktop", Exec="/bin/ls %U", Path="/tmp", StartupWMClass="Wrong")
        analysis = self.analysis(base)
        values = analysis.draft(base, "Test", analysis.command_for(base), "new").values
        self.assertEqual(values, {"Name": "Test", "Exec": "/bin/ls %U", "Icon": "new",
                                  "Path": "/tmp", "StartupWMClass": "Right"})  # fmt: skip
        self.assertTrue(analysis.links_window(base))

    def test_class_that_works_is_kept(self):
        base = entry("right.desktop", Exec="/bin/ls")
        analysis = self.analysis(base, matched=True)
        self.assertEqual(analysis.class_for(base), "")
        self.assertFalse(analysis.links_window(base))
        self.assertEqual(analysis.class_for(None), "Right")

    def test_missing_program_is_replaced(self):
        base = entry("foo.desktop", Exec="/gone/foo", Path="/gone")
        analysis = self.analysis(base)
        self.assertTrue(analysis.needs_command(base))
        self.assertEqual(analysis.command_for(base), "/bin/ls -x")
        self.assertEqual(analysis.workdir_for(base), "/srv/ls")


class SaveTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        originals = desktop.user_dir, desktop.backup_dir
        desktop.user_dir, desktop.backup_dir = lambda: root / "a", lambda: root / "b"
        self.addCleanup(lambda: vars(desktop).update(user_dir=originals[0], backup_dir=originals[1]))

    def test_override_keeps_other_keys_and_undo_restores(self):
        base = entry("foo.desktop", Comment="Keep")
        base.keys.set_string("Desktop Entry", "Name[pt]", "Teste")
        saved = desktop.save(Draft("foo.desktop", {"Name": "Test", "Icon": "one"}, base))
        text = saved.path.read_text()
        for expected in ("Comment=Keep", "Name[pt]=Teste", "Icon=one"):
            self.assertIn(expected, text)
        again = desktop.save(Draft("foo.desktop", {"Icon": "two"}, Entry.load(saved.path, text)))
        self.assertIn("Icon=two", saved.path.read_text())
        again.undo()
        self.assertEqual(saved.path.read_text(), text)
        saved.undo()
        self.assertFalse(saved.path.exists())


class LaunchTest(unittest.TestCase):
    def test_script_arguments_become_absolute(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "tool.py"
            script.touch()
            process = Process(0, os.path.realpath("/usr/bin/python3"), ["python3", "tool.py"],
                              directory, {"PATH": "/usr/bin"})  # fmt: skip
            launch = detect_launch(process)
        self.assertEqual(launch.argv, ["/usr/bin/python3", str(script)])
        self.assertEqual((launch.name, launch.workdir), ("tool", directory))

    def test_opened_documents_are_dropped(self):
        process = Process(0, "/usr/bin/env", ["/usr/bin/env", "--flag", "/etc/passwd"])
        launch = detect_launch(process)
        self.assertEqual(launch.argv, ["/usr/bin/env", "--flag"])
        self.assertEqual(launch.dropped, ["/etc/passwd"])

    def test_inherited_appimage_variables_are_ignored(self):
        env = {"APPIMAGE": "/x/Term.AppImage", "APPDIR": "/tmp/.mount_x"}
        process = Process(0, "/usr/bin/env", ["/usr/bin/env"], env=env)
        self.assertEqual(detect_launch(process).kind, "native")

    def test_wine_program(self):
        with tempfile.TemporaryDirectory() as prefix:
            root = Path(prefix)
            (root / "dosdevices").mkdir()
            (root / "drive_c" / "App").mkdir(parents=True)
            (root / "drive_c" / "App" / "Foo.exe").touch()
            (root / "dosdevices" / "c:").symlink_to("../drive_c")
            process = Process(0, "/usr/lib/wine/wine64-preloader", ["C:\\app\\foo.exe", "-x"],
                              env={"WINEPREFIX": prefix})  # fmt: skip
            launch = detect_launch(process, "foo.exe")
            self.assertEqual(launch.target, str(root / "drive_c/App/Foo.exe"))
            self.assertEqual(launch.argv[:2], ["env", f"WINEPREFIX={prefix}"])
            self.assertEqual(launch.argv[-1], "-x")


class IconTest(unittest.TestCase):
    def test_largest_window_icon_wins(self):
        values = [1, 1, 0xFF000000, 2, 1, 0x80112233, 0xFFFFFFFF]
        width, height, pixels = parse_net_wm_icon(values)
        self.assertEqual((width, height, pixels[:4]), (2, 1, b"\x11\x22\x33\x80"))

    def test_largest_ico_image_wins(self):
        png = b"\x89PNG\r\n\x1a\nbig"
        head = struct.pack("<HHH", 0, 1, 2)
        small = struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, 4, 38)
        big = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 42)
        self.assertEqual(largest_from_ico(head + small + big + b"tiny" + png), png)


class FileTypeTest(unittest.TestCase):
    def file_type(self, mime="", names=(), found="", **values):
        return filetypes.FileType("Foo", mime, list(names), filetypes.Located(found, "T"), **values)

    def test_extension_is_cleaned(self):
        for text in ("*.foo", ".foo", " foo "):
            self.assertEqual(filetypes.parse_extension(text), "foo")
        self.assertEqual(filetypes.parse_extension(".tar.gz"), "tar.gz")
        for text in ("", ".", "a/b", "a*", "../x", "a b"):
            self.assertEqual(filetypes.parse_extension(text), "", text)

    def test_generic_icon_is_not_an_own_icon(self):
        names = ["app-doc", "application-x-foo", "application-x-generic"]
        hidden = self.file_type("application/x-foo", names, "application-x-generic")
        self.assertTrue(hidden.needs_icon)
        # "app-doc" may belong to other types too.
        self.assertEqual(hidden.icon_name, "application-x-foo")
        shown = self.file_type("application/x-foo", names, "app-doc")
        self.assertFalse(shown.needs_icon)
        # The same name would lose to the system's file.
        self.assertEqual(shown.icon_name, "iconfixer-application-x-foo")
        self.assertIn('<icon name="iconfixer-application-x-foo"/>', filetypes.render_type(shown))

    def test_new_type_keeps_the_programs_of_its_parent(self):
        root = ElementTree.fromstring(filetypes.render_type(self.file_type(parent="text/plain")))
        space = "{http://www.freedesktop.org/standards/shared-mime-info}"
        mime = root.find(f"{space}mime-type")
        self.assertEqual(mime.get("type"), "application/x-extension-foo")
        self.assertEqual(mime.find(f"{space}sub-class-of").get("type"), "text/plain")
        self.assertEqual(mime.find(f"{space}glob").get("pattern"), "*.foo")

    def test_theme_directories(self):
        text = """[Icon Theme]
Name=T
[16x16@2x/mimetypes]
Context=MimeTypes
Size=16
Scale=2
[scalable/mimetypes]
Context=MimeTypes
Size=16
MaxSize=512
Type=Scalable
[48x48/apps]
Context=Applications
Size=48
[../../evil]
Context=MimeTypes
Size=48
"""
        self.assertEqual(parse_theme_directories(text),
                         [["16x16@2x/mimetypes", 32], ["scalable/mimetypes", 512]])  # fmt: skip

    def test_restore_removes_only_what_was_created(self):
        icon = icons.from_bytes("", b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"/>')
        name = "application-x-extension-foo"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            foreign = root / "icons/hicolor/48x48/mimetypes/other.png"
            foreign.parent.mkdir(parents=True)
            foreign.write_bytes(b"other")
            with mock.patch.object(filetypes.host, "data_home", lambda: root):
                new = filetypes.FileType("foo", "", [], filetypes.Located("", "hicolor"))
                filetypes.save(new, icon)
                mime = new.new_mime
                # As if the app had been closed and opened again.
                later = filetypes.FileType("foo", mime, [name, "application-x-generic"],
                                           filetypes.Located(name, "hicolor"),
                                           created=filetypes._created_files(mime))  # fmt: skip
                self.assertTrue(later.is_ours)
                filetypes.save(later, icon).undo()
                self.assertEqual(filetypes._created_files(mime), later.created)
                filetypes.save(later, icon)
                filetypes.restore(later)
                self.assertEqual(filetypes._created_files(mime), [])
            self.assertEqual([p for p in root.rglob("*") if name in p.name], [])
            self.assertNotIn("foo", (root / "mime/globs2").read_text())
            self.assertEqual(foreign.read_bytes(), b"other")

    def test_undo_restores_files_and_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "old").write_bytes(b"old")
            (root / "gone").write_bytes(b"gone")
            changes = filetypes.Changes()
            changes.write(root / "old", b"new")
            changes.write(root / "a" / "b" / "c", b"c")
            changes.remove(root / "gone")
            self.assertEqual((root / "old").read_bytes(), b"new")
            changes.undo()
            self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()},
                             {"old": b"old", "gone": b"gone"})  # fmt: skip


class TranslationTest(unittest.TestCase):
    def test_every_text_is_translated(self):
        used = set()
        for path in Path(i18n.__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_":
                    if isinstance(node.args[0], ast.Constant):
                        used.add(node.args[0].value)
        labels = {"Window", "Current", "Theme", "Executable", "App folder", "Chosen",
                  "Generated", "App", *(label for label, _ in filetypes.GENERIC_ICONS)}
        self.assertEqual(used | labels, set(i18n.PORTUGUESE))

    def test_placeholders_match(self):
        for english, portuguese in i18n.PORTUGUESE.items():
            fields = [sorted(re.findall(r"{\w+}", t)) for t in (english, portuguese)]
            self.assertEqual(fields[0], fields[1], english)

    def test_language_order(self):
        self.assertIs(i18n._translations(["fr", "pt_BR", "en", "C"]), i18n.PORTUGUESE)
        self.assertEqual(i18n._translations(["en_US", "en", "pt_BR", "C"]), {})
        self.assertEqual(i18n._translations(["C"]), {})


if __name__ == "__main__":
    unittest.main()
