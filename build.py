"""Build the Windows PotPlayer extension using MSVC and the project's Python environment."""
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent
stage = root / "dist/PotPlayerPlugin"
ext = stage / "Extension"
assets = ext / "BookmarkCut"
lib = ext / "Lib"
search = ext / "Playback/Statistics"
work = root / "build/native-potcut"
for folder in (work, assets, search, lib):
    folder.mkdir(parents=True, exist_ok=True)

name = "PlaybackStatistics - BookmarkCut.as"
extension = (root / name).read_text("utf-8")
match = re.search(r'GetVersion\(\)\s*\{\s*return "(\d+\.\d+\.\d+)";', extension)
if not match:
    sys.exit("扩展入口的 GetVersion() 需要返回三段版本号。")
version = match[1]
parts = (*map(int, version.split(".")), 0)
(work / "release.h").write_text(
    f'#define CUTTER_CAPTION "Tuan Mark Cutter {version}"\n'
    f'#define CUTTER_VERSION "{version}"\n'
    f'#define CUTTER_VERSION_NUM {",".join(map(str, parts))}\n', encoding="ascii")
assembly_info = work / "ReleaseVersion.cs"
assembly_info.write_text(
    'using System.Reflection;\n[assembly: AssemblyProduct("Tuan Mark Cutter")]\n'
    f'[assembly: AssemblyVersion("{version}.0")]\n[assembly: AssemblyFileVersion("{version}.0")]\n'
    f'[assembly: AssemblyInformationalVersion("{version}")]\n', encoding="ascii")

vs_root = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio"
locator = vs_root / "Installer/vswhere.exe"
install_dir = os.environ.get("VSINSTALLDIR", "")
if not install_dir and locator.is_file():
    install_dir = subprocess.check_output(
        [str(locator), "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath", "-utf8"], encoding="utf-8-sig").strip()
vc_tools = (Path(install_dir) if install_dir else vs_root / "2022/BuildTools") / "VC/Auxiliary/Build"
for arch, vc in (("x86", "32"), ("x64", "64")):
    setup = vc_tools / f"vcvars{vc}.bat"
    if not setup.is_file():
        sys.exit(f"找不到 {setup.name}，请安装 Visual Studio 的 x86 / x64 C++ 工具链。")
    symbol = " ".join("/EXPORT:" + n + ("=_" + n + "@0" if arch == "x86" else "")
                      for n in ("EnableBookmarkPage", "DisableBookmarkPage"))
    batch = work / f"compile-{arch}.cmd"
    batch.write_text('@echo off\ncall "%POTCUT_VCVARS%" >nul || exit /b 1\n'
                     'rc /nologo /i "." /i "%POTCUT_SOURCE%" /fo panel.res "%POTCUT_SOURCE%\\panel.rc" || exit /b 1\n'
                     'cl /nologo /utf-8 /std:c++17 /EHsc /O2 /MT /LD "%POTCUT_SOURCE%\\panel.cpp" panel.res '
                     f'/link /OUT:"%POTCUT_LIB%\\BookmarkCut-{arch}.dll" /IMPLIB:panel.lib {symbol} user32.lib ole32.lib uuid.lib\n',
                     encoding="ascii")
    env = dict(os.environ, POTCUT_VCVARS=str(setup), POTCUT_SOURCE=str(root), POTCUT_LIB=str(lib))
    subprocess.run([os.environ["COMSPEC"], "/d", "/c", batch.name], cwd=work, env=env, check=True)
worker_version = work / "worker-version.txt"
worker_version.write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={parts}, prodvers={parts}, fileType=1),
    kids=[StringFileInfo([StringTable('040904b0', [
        StringStruct('ProductName', 'Tuan Mark Cutter'), StringStruct('ProductVersion', '{version}'),
        StringStruct('FileDescription', 'Tuan Mark Cutter Worker'), StringStruct('FileVersion', '{version}')])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="ascii")
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onefile", "--log-level", "WARN",
       "--version-file", str(worker_version),
       "--icon", str(root / "12.ico"),
       "--name", "BookmarkCutWorker", "--paths", str(root), "--specpath", str(work), "--distpath", str(assets),
       "--workpath", str(work), "--hidden-import", "win32com.client", "--hidden-import", "win32com.server.util"]
for package in ("guessit", "babelfish", "rebulk"):
    cmd.extend(("--collect-all", package))
subprocess.run(cmd+[str(root/"worker.py")], cwd=root, check=True)
ffmpeg_path = shutil.which("ffmpeg.exe")
if not ffmpeg_path or not Path(ffmpeg_path).with_name("ffprobe.exe").is_file():
    sys.exit("请将同时包含 ffmpeg.exe 和 ffprobe.exe 的目录加入 PATH。")
ffmpeg = Path(ffmpeg_path)
shutil.copy2(ffmpeg, assets/"ffmpeg.exe")
shutil.copy2(ffmpeg.with_name("ffprobe.exe"), assets/"ffprobe.exe")
runtime_dlls = sorted(ffmpeg.parent.glob("*.dll"))
for dll in runtime_dlls:
    shutil.copy2(dll, assets/dll.name)
notices = [Path(n) for n in ("LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md")]
notices += sorted(f.relative_to(root) for f in (root / "licenses").iterdir() if f.is_file())
for notice in notices:
    target = assets / notice
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / notice, target)
(search/name).write_text(extension, encoding="utf-8-sig")
payload = [assets / n for n in ("BookmarkCutWorker.exe", "ffmpeg.exe", "ffprobe.exe")]
payload += [assets / dll.name for dll in runtime_dlls]
payload += [assets / notice for notice in notices]
payload += [lib / f"BookmarkCut-{arch}.dll" for arch in ("x86", "x64")]
with zipfile.ZipFile(work/"Plugin.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
    for component in [*payload, search/name]:
        archive.write(component, component.relative_to(stage))
manifest = work / "setup.manifest"
manifest.write_text('<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">'
                    '<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>'
                    '<requestedExecutionLevel level="requireAdministrator" uiAccess="false"/>'
                    '</requestedPrivileges></security></trustInfo></assembly>', encoding="utf-8")
csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
installer = root / "dist" / f"Tuan-Mark-Cutter-{version}-Setup.exe"
subprocess.run([str(csc), "/nologo", "/target:winexe", "/codepage:65001", "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
                "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll",
                f"/win32manifest:{manifest}", f"/win32icon:{root / '12.ico'}", f"/resource:{work / 'Plugin.zip'},Plugin.zip",
                f"/out:{installer}", str(root/"Setup.cs"), str(assembly_info)], check=True)
shutil.copy2(installer, installer.with_name("InstallPotPlayerBookmarkCut.exe"))

