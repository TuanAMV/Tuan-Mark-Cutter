// Loaded by PotPlayer's playback extension manager.
string GetTitle() { return "Tuan Mark Cutter"; }
string GetVersion() { return "0.8.1"; }
string GetDesc() { return "在原生书签编辑器中选择区间、命名和导出"; }
uintptr panelLibrary = 0;
void OnInitialize()
{
    if (panelLibrary != 0) return;
    string arch = HostIsWin64() ? "x64" : "x86";
    panelLibrary = HostLoadLibrary("BookmarkCut-" + arch + ".dll");
    if (panelLibrary != 0) {
        uintptr install = HostGetProcAddress(panelLibrary, "EnableBookmarkPage");
        if (install != 0) HostCallProcInt(install, "");
    }
}
// PotPlayer discovers playback extensions by this callback, including on first launch.
void PlaybackOpen(const string &in path) {}
void OnFinalize()
{
    if (panelLibrary != 0) {
        uintptr stop = HostGetProcAddress(panelLibrary, "DisableBookmarkPage");
        if (stop != 0) HostCallProcInt(stop, "");
        HostFreeLibrary(panelLibrary);
        panelLibrary = 0;
    }
}

