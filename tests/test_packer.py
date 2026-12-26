"""只用临时项目测试打包，禁止向仓库资源或构建目录写包。"""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from src.config import AppConfig
from src.project import Project
from tools.packer import build, inspect_archive, plan


class TestPacker(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "另一款游戏"
        self.assets = self.root / "resources"
        self.output = self.root / "out"
        (self.assets / "scripts").mkdir(parents=True)
        (self.assets / "images/图集").mkdir(parents=True)
        (self.assets / "scripts/intro.ws").write_text('"测试用对白"', encoding="utf-8")
        (self.assets / "images/图集/空 格.bin").write_bytes(bytes(range(256)) * 10)
        (self.assets / "images/empty.dat").write_bytes(b"")
        (self.root / "saves").mkdir()
        (self.root / "saves/slot_001.json").write_text("{}")
        self.project = self.configure('game = ["scripts"]\nimage = ["images"]')

    def configure(self, packages: str) -> Project:
        path = self.root / "game.toml"
        path.write_text('[game]\ntitle = "另一个故事"\nentry = "intro.ws"\n'
                        '[packages]\n' + packages, encoding="utf-8")
        return Project.load(path)

    def test_shared_configuration(self):
        cfg = AppConfig.from_project(self.project)
        self.assertEqual(cfg.story_title, "另一个故事")
        self.assertEqual(cfg.opening_script, "intro.ws")
        self.assertEqual(Path(cfg.resource_root), self.assets)
        self.assertEqual(Path(cfg.save_path), self.root / "saves")
        self.assertEqual(self.project, Project.load(self.root))

    def test_ui_extension_stays_outside_assets(self):
        file = self.root / "game.toml"
        project = file.read_text(encoding="utf8")
        for module in ("../other.py", "resources/unsafe.py", "not_python.json"):
            file.write_text(project + f'\n[ui]\nmodule="{module}"\n', encoding="utf8")
            with self.assertRaises(ValueError):
                Project.load(file)
        file.write_text(project + '\n[ui]\ntitle="ui/title.json"\nsettings="ui/options.json"\n'
                        'slots="ui/list.json"\nconfirm="ui/dialog.json"\n'
                        'dialogue="ui/say.json"\nchoices="ui/branch.json"\nbacklog="ui/log.json"\nmusic="ui/listen.json"\n'
                        'cg="ui/pics.json"\ncharacters="ui/actors.json"\nmodule="components/main.py"\n',
                        encoding="utf8")
        cfg = AppConfig.from_project(Project.load(self.root))
        self.assertEqual(cfg.title_layout, "ui/title.json")
        self.assertEqual(cfg.settings_layout, "ui/options.json")
        self.assertEqual(cfg.slots_layout, "ui/list.json")
        self.assertEqual(cfg.confirm_layout, "ui/dialog.json")
        self.assertEqual(cfg.dialogue_layout, "ui/say.json")
        self.assertEqual(cfg.choices_layout, "ui/branch.json")
        self.assertEqual(cfg.backlog_layout, "ui/log.json")
        self.assertEqual(cfg.music_layout, "ui/listen.json")
        self.assertEqual(cfg.cg_layout, "ui/pics.json")
        self.assertEqual(cfg.characters_layout, "ui/actors.json")
        self.assertEqual(cfg.ui_module, self.root / "components" / "main.py")

    def test_roundtrip_and_empty_file(self):
        groups = plan(self.project)
        self.assertFalse(self.output.exists())
        build(self.project, groups, self.output)
        for group, entries in groups.items():
            package = self.output / (group + ".wpk")
            self.assertEqual(inspect_archive(package, verify=True), entries)
            with zipfile.ZipFile(package) as archive:
                for info in archive.infolist():
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                    self.assertEqual(info.file_size, info.compress_size)
                    self.assertEqual(archive.read(info), (self.assets / info.filename).read_bytes())
        self.assertEqual(set(groups["image"]), {"images/图集/空 格.bin",
                                                "images/empty.dat"})
        self.assertEqual(set(groups["game"]), {"scripts/intro.ws"})

    def test_rebuild_and_staging(self):
        groups = plan(self.project)
        build(self.project, groups, self.output)
        old = (self.output / "game.wpk").read_bytes()
        with self.assertRaises(ValueError):
            build(self.project, groups, self.output)
        (self.assets / "images/empty.dat").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            build(self.project, groups, self.output, replace=True)
        self.assertEqual((self.output / "game.wpk").read_bytes(), old)
        build(self.project, plan(self.project, "image"), self.output, replace=True)
        self.assertEqual(inspect_archive(self.output / "image.wpk", verify=True)["images/empty.dat"], 7)

    def test_reject_bad_inputs(self):
        for line in ('bad = ["../saves"]', 'bad = ["missing"]', 'bad = ["images","images/empty.dat"]',
                     'bad = ["scripts"]\nBAD = ["images"]', '"../bad" = ["scripts"]', 'bad = []'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                plan(self.configure(line))
        with self.assertRaises(ValueError):
            build(self.project, plan(self.project), self.assets / "nested")
        with self.assertRaises(ValueError):
            plan(self.project, "unknown")

    def test_reject_compression_invalid_path_and_corruption(self):
        target = self.root / "bad.wpk"
        for path, method in [("file.txt", zipfile.ZIP_DEFLATED), ("../file", zipfile.ZIP_STORED)]:
            with zipfile.ZipFile(target, "w", compression=method) as archive:
                archive.writestr(path, b"hello")
            with self.assertRaises(ValueError):
                inspect_archive(target, verify=True)
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr("a.txt", b"hello")
        target.write_bytes(target.read_bytes().replace(b"hello", b"hullo"))
        with self.assertRaises(ValueError):
            inspect_archive(target, verify=True)

    def test_cli_without_site_packages(self):
        cli = [sys.executable, "-IS", str(Path("tools/packer.py").resolve())]

        def run(*args):
            subprocess.run([*cli, *args], cwd=self.root, capture_output=True, check=True)

        run("plan", "--project", ".")
        self.assertFalse((self.root / "build").exists())
        run("build", "--project", ".", "--only", "image")
        for command in ("list", "verify"):
            run(command, "build/data/image.wpk")
        self.assertFalse((self.root / "build/data/game.wpk").exists())
