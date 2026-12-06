using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using Microsoft.Win32;
using System.Text;
using System.Text.RegularExpressions;
using System.Runtime.InteropServices;

class BookmarkCutSetup
{
    const string Title = "Tuan Mark Cutter";
    static void AddCandidate(List<string> paths, string raw)
    {
        if (String.IsNullOrWhiteSpace(raw)) return;
        try {
            string path = Environment.ExpandEnvironmentVariables(raw).Trim().Trim('"');
            path = Regex.Replace(path, @"(?i)\.exe["" ]*(?:,[-0-9 ]+)?$", ".exe");
            if (path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) path = Path.GetDirectoryName(path);
            if (IsPlayer(path) && !paths.Exists(x => String.Equals(x,path,StringComparison.OrdinalIgnoreCase))) paths.Add(path);
        } catch (ArgumentException) { }
    }
    public static List<string> Detect()
    {
        var paths = new List<string>();
        foreach (string exe in new[]{"PotPlayerMini","PotPlayerMini64","PotPlayer","PotPlayer64"})
            foreach (var proc in Process.GetProcessesByName(exe)) using (proc) {
                try { AddCandidate(paths, proc.MainModule.FileName); }
                catch (System.ComponentModel.Win32Exception) { } catch (InvalidOperationException) { }
            }
        foreach (var hive in new[]{RegistryHive.CurrentUser,RegistryHive.LocalMachine})
        foreach (var view in new[]{RegistryView.Registry32,RegistryView.Registry64})
        using (var root = RegistryKey.OpenBaseKey(hive,view)) {
            foreach (var executable in new[]{"PotPlayerMini.exe","PotPlayerMini64.exe"})
            using (var key = root.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\App Paths\" + executable))
                if (key != null) AddCandidate(paths,key.GetValue(null) as string);
            using (var uninstall = root.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall"))
                if (uninstall != null) foreach (var sub in uninstall.GetSubKeyNames())
                    using (var key = uninstall.OpenSubKey(sub)) {
                        if (key == null || Convert.ToString(key.GetValue("DisplayName")).IndexOf("PotPlayer",StringComparison.OrdinalIgnoreCase)<0) continue;
                        foreach (var value in new[]{"InstallLocation","DisplayIcon","UninstallString"}) AddCandidate(paths,key.GetValue(value) as string);
                    }
        }
        foreach (var env in new[]{"ProgramFiles(x86)","ProgramW6432","ProgramFiles"}) {
            string root=Environment.GetEnvironmentVariable(env);
            if(!String.IsNullOrEmpty(root)) AddCandidate(paths,Path.Combine(root,"DAUM","PotPlayer"));
        }
        return paths;
    }
    static bool IsPlayer(string path)
    {
        return File.Exists(Path.Combine(path, "PotPlayerMini.exe")) ||
               File.Exists(Path.Combine(path, "PotPlayerMini64.exe"));
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)]
    static extern int GetPrivateProfileInt(string section,string key,int fallback,string file);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern bool WritePrivateProfileString(string section,string key,string value,string file);

    static void InitializeBookmarkPin(string player,List<KeyValuePair<string,string>> installed)
    {
        const string section="Dialog408", marker="TuanMarkCutterPinInitialized";
        foreach(string profile in new[]{"PotPlayerMini","PotPlayerMini64"}) {
            if(!File.Exists(Path.Combine(player,profile+".exe")))continue;
            string ini=Path.Combine(player,profile+".ini");
            if(File.Exists(ini)){
                if(GetPrivateProfileInt(section,marker,0,ini)==1)continue;
                string backup=ini+"."+Guid.NewGuid().ToString("N")+".bak",part=backup+".ini";
                try {
                    File.Copy(ini,part);
                    if(!WritePrivateProfileString(section,"TopMost","1",part) ||
                       !WritePrivateProfileString(section,marker,"1",part))
                        throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                    File.Replace(part,ini,backup);
                    installed.Add(new KeyValuePair<string,string>(ini,backup));
                } finally {if(File.Exists(part))File.Delete(part);}
            } else {
                using(var hive=RegistryKey.OpenBaseKey(RegistryHive.CurrentUser,
                          profile.EndsWith("64")?RegistryView.Registry64:RegistryView.Registry32))
                using(var k=hive.CreateSubKey(@"Software\DAUM\"+profile+@"\"+section)){
                    if(Object.Equals(k.GetValue(marker),1))continue;
                    k.SetValue("TopMost",1,RegistryValueKind.DWord);
                    k.SetValue(marker,1,RegistryValueKind.DWord);
                }
            }
        }
    }

    // The script is the last file in the archive, so a first install becomes
    // visible to PotPlayer only after all its components are in place.
    public static void Install(string player)
    {
        if (!IsPlayer(player)) throw new IOException("请选择包含 PotPlayerMini.exe 或 PotPlayerMini64.exe 的目录。");
        using (var payload = Assembly.GetExecutingAssembly().GetManifestResourceStream("Plugin.zip"))
        using (var zip = new ZipArchive(payload))
        {
            var installed = new List<KeyValuePair<string, string>>();
            try {
                foreach (var entry in zip.Entries) {
                    string target = Path.Combine(player, entry.FullName);
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    string token = Guid.NewGuid().ToString("N");
                    string part = target + "." + token;
                    string backup = File.Exists(target) ? target + "." + token + ".bak" : null;
                    try {
                        entry.ExtractToFile(part);
                        if (backup != null) File.Replace(part, target, backup);
                        else File.Move(part, target);
                        installed.Add(new KeyValuePair<string, string>(target, backup));
                    } finally { if (File.Exists(part)) File.Delete(part); }
                }
                string languages = Path.Combine(player,"Language");
                if (Directory.Exists(languages)) foreach (string lang in Directory.GetFiles(languages,"*.ini")) {
                    byte[] old=File.ReadAllBytes(lang);
                    Encoding enc;
                    if(old.Length>1 && old[0]==255 && old[1]==254) enc=Encoding.Unicode;
                    else if(old.Length>1 && old[0]==254 && old[1]==255) enc=Encoding.BigEndianUnicode;
                    else enc=Encoding.GetEncoding(28591); // One byte per character, preserving legacy locales and any UTF-8 BOM.
                    string content=enc.GetString(old);
                    string version=typeof(BookmarkCutSetup).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>().InformationalVersion;
                    string updated=Regex.Replace(content,@"(?ms)^\[StringTable\][^\r\n]*\r?\n.*?(?=^\[|\z)",
                        section=>Regex.Replace(section.Value,@"(?m)^(180[34])=[^\t\r\n]*",
                            item=>item.Groups[1].Value+"="+Title+(item.Groups[1].Value=="1804"?" "+version:"")));
                    if(content==updated) continue;
                    string backup=lang+"."+Guid.NewGuid().ToString("N")+".bak", part=backup+".tmp";
                    try {
                        File.WriteAllBytes(part,enc.GetBytes(updated)); File.Replace(part,lang,backup);
                        installed.Add(new KeyValuePair<string,string>(lang,backup));
                    } finally { if (File.Exists(part)) File.Delete(part); }
                }
                InitializeBookmarkPin(player,installed);
            } catch {
                installed.Reverse();
                foreach (var item in installed) {
                    if (item.Value != null) File.Replace(item.Value, item.Key, null);
                    else File.Delete(item.Key);
                }
                throw;
            }
            foreach (var item in installed) if (item.Value != null) File.Delete(item.Value);
        }
    }

    static string PlayerDirectory(string input)
    {
        string path=Environment.ExpandEnvironmentVariables(input.Trim().Trim('"'));
        if (path.Length==0 || !Path.IsPathRooted(path)) return null;
        string file=Path.GetFileName(path);
        if (String.Equals(file,"PotPlayerMini.exe",StringComparison.OrdinalIgnoreCase) ||
            String.Equals(file,"PotPlayerMini64.exe",StringComparison.OrdinalIgnoreCase))
            path=Path.GetDirectoryName(path);
        return IsPlayer(path) ? Path.GetFullPath(path) : null;
    }

    static string ChoosePlayerDirectory(List<string> found)
    {
        using(var icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath))
        using(var form=new Form()) {
            form.Icon=icon;
            form.Text=Title+" "+Application.ProductVersion+" 安装";
            form.AutoScaleMode=AutoScaleMode.Font;
            form.StartPosition=FormStartPosition.CenterScreen;
            form.FormBorderStyle=FormBorderStyle.FixedDialog;
            form.MinimizeBox=false;
            form.MaximizeBox=false;
            form.ClientSize=new Size(580,148);
            var label=new Label {Text="PotPlayer 安装目录", AutoSize=true, Location=new Point(14,14)};
            var path=new TextBox {Text=found.Count>0 ? found[0] : "", Location=new Point(16,39), Width=457, TabIndex=0};
            var browse=new Button {Text="浏览…", Bounds=new Rectangle(484,37,80,26), TabIndex=1};
            var hint=new Label {Text="可粘贴文件夹或播放器 EXE 的完整路径。", AutoSize=true, Location=new Point(14,72)};
            var install=new Button {Text="安装", Bounds=new Rectangle(394,106,80,28), TabIndex=2};
            var cancel=new Button {Text="取消", Bounds=new Rectangle(484,106,80,28), DialogResult=DialogResult.Cancel, TabIndex=3};
            form.Controls.AddRange(new Control[]{label,path,browse,hint,install,cancel});
            form.AcceptButton=install;
            form.CancelButton=cancel;
            form.Shown+=delegate { path.Focus(); path.SelectAll(); };
            browse.Click+=delegate {
                using(var picker=new FolderBrowserDialog()) {
                    picker.Description="选择 PotPlayer 的安装目录";
                    picker.ShowNewFolderButton=false;
                    string typed=Environment.ExpandEnvironmentVariables(path.Text.Trim().Trim('"'));
                    if(Directory.Exists(typed)) picker.SelectedPath=typed;
                    else if(File.Exists(typed)) picker.SelectedPath=Path.GetDirectoryName(Path.GetFullPath(typed));
                    if(picker.ShowDialog(form)==DialogResult.OK) path.Text=picker.SelectedPath;
                }
            };
            string selected=null;
            install.Click+=delegate {
                try { selected=PlayerDirectory(path.Text); }
                catch(ArgumentException) { selected=null; }
                catch(NotSupportedException) { selected=null; }
                catch(PathTooLongException) { selected=null; }
                if(selected!=null) { form.DialogResult=DialogResult.OK; return; }
                hint.Text="未找到 PotPlayerMini.exe 或 PotPlayerMini64.exe，请检查路径。";
                hint.ForeColor=Color.Firebrick;
                path.Focus();
            };
            return form.ShowDialog()==DialogResult.OK ? selected : null;
        }
    }

    [STAThread]
    static int Main()
    {
        Application.EnableVisualStyles();
        try {
            string folder=ChoosePlayerDirectory(Detect());
            if(folder==null)return 1;
            Install(folder);
            MessageBox.Show("已安装到 " + folder + "\n重新打开 PotPlayer，在播放窗口按 Ctrl+Alt+M。", Title);
            return 0;
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, "书签剪辑安装失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}

