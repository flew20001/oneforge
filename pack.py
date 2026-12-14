"""Build deterministic zip assets from an explicit set of files."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

plugin = Path("plugins/oneforge")
skill = plugin / "skills/oneforge"
version = json.loads((plugin/"plugin.json").read_text())["version"]
assert json.loads((plugin/".codex-plugin/plugin.json").read_text())["version"] == version
dist = Path("dist")
dist.mkdir(exist_ok=True)
files = [skill / name for name in ["SKILL.md", "agents/openai.yaml", "references/journeys.md",
                                     "references/browser.md", "references/stateful.md",
                                     "references/timing.md", "scripts/oneforge_budget.py", "scripts/oneforge_trials.py", "scripts/brief.py", "scripts/forge.py", "scripts/report.py",
                                     "scripts/session.py", "scripts/oneforge_web.py"]]
assets = [plugin/"assets"/(name+".svg") for name in ("logo","logo-dark","icon","icon-dark")]
meta = assets + [Path(".agents/plugins/marketplace.json"),plugin/"plugin.json",plugin/".codex-plugin/plugin.json"]
checksums = []
for kind, base, sources in [("skill",skill.parent,files),("codex",Path("."),meta+files),
                             ("directory",plugin,[plugin/"plugin.json"]+assets+files)]:
    asset = dist / f"oneforge-{kind}-{version}.zip"
    with ZipFile(asset,"w") as z:
        for path in sources:
            assert path.is_file() and not path.is_symlink()
            name = path.relative_to(base).as_posix()
            data = path.read_bytes().replace(b"\r\n",b"\n")
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            z.writestr(info,data,compress_type=ZIP_DEFLATED)
    with ZipFile(asset) as z:
        assert z.testzip() is None
        if kind == "directory":
            data = json.loads(z.read("plugin.json"))
            ui = data["extensions"]["com.openai"]["interface"]
            assert ui == json.loads((plugin/".codex-plugin/plugin.json").read_text())["interface"]
            assert "skills/oneforge/SKILL.md" in z.namelist()
            for key in ("logo", "logoDark", "composerIcon", "composerIconDark"):
                assert ui[key].startswith("./") and ui[key][2:] in z.namelist()
            for field, limit in dict(displayName=30,shortDescription=30,longDescription=4000,
                                     developerName=80,category=80).items():
                assert 0 < len(ui[field].strip()) <= limit
            assert len(ui["defaultPrompt"]) <= 3 and all(len(p) <= 128 for p in ui["defaultPrompt"])
    checksums.append(f"{hashlib.sha256(asset.read_bytes()).hexdigest()}  {asset.name}")
(dist / "SHA256SUMS.txt").write_text("\n".join(checksums)+"\n",encoding="ascii",newline="\n")
print(*checksums,sep="\n")
