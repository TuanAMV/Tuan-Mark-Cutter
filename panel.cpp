#define UNICODE
#define _UNICODE
#include <windows.h>
#include <commctrl.h>
#include <shobjidl.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>
#include <memory>
#include <algorithm>
#include <sstream>
#pragma comment(lib,"advapi32.lib")
#pragma comment(lib,"gdi32.lib")

namespace fs = std::filesystem;
using std::wstring;
static HMODULE module;
static volatile LONG listening, stopping;
static DWORD listenerThread;
static bool shortcutReady;
static const wchar_t pageProp[] = L"BookmarkCut.Page";
static constexpr int comboIds[]={111,112,123,126,127,151,155};
struct Page {
    HWND player{}, editor{}, window{}, caption{}, switcher{};
    std::vector<HWND> nativeControls;
    RECT footerLayout{};
    bool nativeView{};
    HANDLE job{};
    bool reading{};
    bool initialRead{true};
    bool confirming{}, reopenPosted{};
    ULONGLONG reopenDeadline{};
    RECT previousFrame{};
    int formats[2]{0,0};
    HBRUSH background{},input{};
    COLORREF bodyColor{},inputColor{},bodyText{},inputText{};
    fs::path request, reply;
    wstring source, reportedSource;
    ULONGLONG nextPoll{};
    using Mark=std::pair<long long,wstring>;
    std::vector<Mark> marks;
    ~Page() {
        if (job) CloseHandle(job);
        if(background)DeleteObject(background);
        if(input)DeleteObject(input);
        std::error_code ec;
        fs::remove(request,ec); fs::remove(reply,ec);
    }
};
static void status(Page* p, const wstring& text) { SetDlgItemTextW(p->window,119,text.c_str()); }
static wstring field(HWND page,int id) {
    HWND item=GetDlgItem(page,id);
    wstring s(GetWindowTextLengthW(item)+1,L'\0');
    s.resize(GetWindowTextW(item,s.data(),static_cast<int>(s.size())));
    return s;
}
#include "presets.inc"
static void buttons(Page* p) {
    HWND w=p->window;
    int a=(int)SendDlgItemMessageW(w,111,CB_GETCURSEL,0,0);
    int b=(int)SendDlgItemMessageW(w,112,CB_GETCURSEL,0,0);
    bool valid=a>=0 && b>=0 && (size_t)a<p->marks.size() && (size_t)b<p->marks.size() && p->marks[a].first<p->marks[b].first;
    EnableWindow(GetDlgItem(w,121),!p->job && valid);
    EnableWindow(GetDlgItem(w,120),!p->job);
    EnableWindow(GetDlgItem(w,158),!p->job && !p->marks.empty());
    EnableWindow(GetDlgItem(w,159),!p->job);
    if(p->switcher)EnableWindow(GetDlgItem(p->switcher,160),!p->job || p->reading);
}
static wstring itemText(HWND tree,HTREEITEM node) {
    std::vector<wchar_t> buf(256);
    for(;;){
        TVITEMW item{};item.mask=TVIF_TEXT;item.hItem=node;
        item.pszText=buf.data();item.cchTextMax=(int)buf.size();
        if(!TreeView_GetItem(tree,&item))return {};
        size_t len=wcslen(buf.data());
        if(len+1<buf.size() || buf.size()>=65536)return wstring(buf.data(),len);
        buf.resize(buf.size()*2);
    }
}
static bool isBookmarkEditor(HWND dialog) {
    // PotPlayer reuses tree ID 3315 in Preferences and several other dialogs.
    // These direct children belong together in the bookmark editor (dialog 408).
    static constexpr struct {int id;const wchar_t* cls;} controls[]={
        {3315,L"SysTreeView32"},{3004,L"ComboBox"},{3069,L"Edit"},{3070,L"Edit"},{3031,L"Button"}
    };
    for(const auto& control:controls){
        HWND item=GetDlgItem(dialog,control.id);
        wchar_t cls[32]{};
        if(!item || GetParent(item)!=dialog || !GetClassNameW(item,cls,32) || _wcsicmp(cls,control.cls))return false;
    }
    return true;
}
static HTREEITEM fileGroup(HWND tree,const fs::path& path) {
    if(!tree || path.empty())return nullptr;
    for(auto root=TreeView_GetRoot(tree);root;root=TreeView_GetNextSibling(tree,root)){
        wstring group=itemText(tree,root);
        auto sep=group.rfind(L" / "),prefix=group.find(L" - ");
        if(sep==wstring::npos || prefix==wstring::npos || prefix+3>sep)continue;
        if(_wcsicmp(path.filename().c_str(),group.substr(prefix+3,sep-prefix-3).c_str()) ||
           _wcsicmp(path.parent_path().c_str(),fs::path(group.substr(sep+3)).lexically_normal().c_str()))continue;
        return root;
    }
    return nullptr;
}
static std::vector<Page::Mark> currentMarks(Page* p) {
    std::vector<Page::Mark> marks;
    HWND tree=GetDlgItem(p->editor,3315);
    auto root=fileGroup(tree,p->source);
    if(root){
        if(!(TreeView_GetItemState(tree,root,TVIS_EXPANDED)&TVIS_EXPANDED))
            TreeView_Expand(tree,root,TVE_EXPAND);
        for(auto child=TreeView_GetChild(tree,root);child;child=TreeView_GetNextSibling(tree,child)){
            wstring label=itemText(tree,child);
            auto end=label.find(L']');int h,m,s,ms;
            if(end==wstring::npos || swscanf_s(label.c_str(),L"[%d:%2d:%2d.%3d",&h,&m,&s,&ms)!=4)continue;
            auto title=label.find_first_not_of(L" \t",end+1);
            marks.emplace_back(((h*60LL+m)*60+s)*1000+ms,label.substr(1,end-1)+L"   "+
                               (title==wstring::npos?L"":label.substr(title)));
        }
    }
    std::stable_sort(marks.begin(),marks.end(),[](const auto& a,const auto& b){return a.first<b.first;});
    return marks;
}
static void refreshMarks(Page* p,bool force=false) {
    auto next=currentMarks(p);
    if(next==p->marks && !force)return;
    HWND w=p->window;
    for(int id:{111,112}){
        int old=selection(w,id),sel=-1;
        SendDlgItemMessageW(w,id,CB_RESETCONTENT,0,0);
        for(size_t i=0;i<next.size();i++){
            SendDlgItemMessageW(w,id,CB_ADDSTRING,0,(LPARAM)next[i].second.c_str());
            if(old>=0 && (size_t)old<p->marks.size() && next[i].first==p->marks[old].first)sel=(int)i;
        }
        if(next.size()==2 && next[0].first!=next[1].first)sel=id==111?0:1;
        setSelection(w,id,sel);
    }
    p->marks=std::move(next);buttons(p);
    if(p->job && !p->reading)return;
    if(p->source.empty())status(p,L"请先在 PotPlayer 中播放本地视频。");
    else if(p->marks.size()<2)status(p,p->marks.empty()?L"还没有书签。在播放器按 P 添加起点和终点，列表会自动更新。":
                                                        L"已读取 1 个书签，在播放器按 P 添加另一个。");
    else status(p,p->marks.size()==2 && p->marks[0].first<p->marks[1].first?L"已选中两个书签。":L"请选择起点和终点。");
}
static void clearMarks(Page* p) {
    if(p->job || p->marks.empty() || p->source!=p->reportedSource)return;
    const wstring source=p->source;
    wstring question=L"清空「"+fs::path(source).filename().wstring()+L"」的全部书签？";
    p->confirming=true;
    int answer=MessageBoxW(p->window,question.c_str(),L"Tuan Mark Cutter",MB_YESNO|MB_DEFBUTTON2|MB_ICONQUESTION);
    p->confirming=false;
    if(answer!=IDYES)return;
    if(source!=p->reportedSource || source!=p->source || p->job || !isBookmarkEditor(p->editor)){
        status(p,L"视频或书签窗口已切换，已取消清理。");return;
    }
    HWND tree=GetDlgItem(p->editor,3315),remove=GetDlgItem(p->editor,3027);
    auto group=fileGroup(tree,source);
    if(!group || !remove || !TreeView_SelectItem(tree,group) || TreeView_GetSelection(tree)!=group ||
       !IsWindowEnabled(remove)){refreshMarks(p,true);return;}
    // The editor's Remove command applies to its selected file group.
    SendMessageW(p->editor,WM_COMMAND,MAKEWPARAM(3027,BN_CLICKED),(LPARAM)remove);
    refreshMarks(p,true);
    status(p,p->marks.empty()?L"已清空当前视频的书签。":L"书签仍在列表中，请重试。");
}
static fs::path payload() {
    wchar_t buf[32768];
    GetModuleFileNameW(module,buf,32768);
    return fs::path(buf).parent_path().parent_path()/L"BookmarkCut";
}
static void clearAllMarks(Page* p) {
    if(p->job || p->confirming || !isBookmarkEditor(p->editor))return;
    HWND clear=GetDlgItem(p->editor,3029),tree=GetDlgItem(p->editor,3315);
    if(!clear || !IsWindowEnabled(clear)){
        status(p,L"当前没有可清理的播放器书签。");return;
    }
    // PotPlayer owns both the scope of its library and the confirmation dialog.
    p->confirming=true;
    SendMessageW(p->editor,WM_COMMAND,MAKEWPARAM(3029,BN_CLICKED),(LPARAM)clear);
    p->confirming=false;
    refreshMarks(p,true);
    if(!TreeView_GetCount(tree))status(p,L"已清空播放器中的全部书签。独立 .pbf 文件可在播放时重新载入。");
}
static bool writeRequest(const fs::path& fn,const std::vector<wstring>& lines) {
    std::ofstream out(fn,std::ios::binary|std::ios::trunc);
    out.write("\xff\xfe",2);
    for (auto& line:lines) {
        out.write((const char*)line.data(),line.size()*sizeof(wchar_t)); out.write("\n\0",2);
    }
    out.close(); return (bool)out;
}
static std::vector<wstring> replyLines(const fs::path& fn) {
    std::ifstream file(fn,std::ios::binary|std::ios::ate);
    if (!file) return {};
    auto len=(long long)file.tellg();
    if (len<2 || len%2 || len>32*1024*1024) return {};
    wstring content((size_t)len/2,0);
    file.seekg(0);file.read((char*)content.data(),len);
    if (!file || content.front()!=0xfeff) return {};
    std::vector<wstring> lines;
    size_t begin=1,end;
    while ((end=content.find(L'\n',begin))!=wstring::npos) {
        lines.push_back(content.substr(begin,end-begin));begin=end+1;
    }
    return lines;
}
static void launch(Page* p,bool read) {
    if (p->job) return;
    HWND w=p->window;
    std::vector<wstring> lines;
    if (read) {
        lines={L"read",p->source};
    } else {
        int a=(int)SendDlgItemMessageW(w,111,CB_GETCURSEL,0,0);
        int b=(int)SendDlgItemMessageW(w,112,CB_GETCURSEL,0,0);
        if (a<0 || b<0 || (size_t)a>=p->marks.size() || (size_t)b>=p->marks.size() || p->marks[a].first>=p->marks[b].first || !validateVideo(p)) return;
        lines={L"export",p->source,std::to_wstring(p->marks[a].first),std::to_wstring(p->marks[b].first),field(w,117)};
        const wchar_t* formats[]={L"source",L"mp4",L"mkv",L"mov",L"ts"};
        lines.push_back(precise(p)?L"precise":L"copy");
        int fmt=selection(w,127);
        lines.push_back(precise(p)&&fmt==3?L"gif":formats[std::clamp(fmt+(precise(p)?1:0),0,4)]);
        for(int id:{141,143,146})lines.push_back(field(w,id));
        for (int id=113;id<=116;id++) lines.push_back(field(w,id));
        for(int id:{151,153,155,157})lines.push_back(field(w,id));
    }
    std::error_code ec;fs::remove(p->reply,ec);
    if (!writeRequest(p->request,lines)) {status(p,L"无法写入临时目录。");buttons(p);return;}
    auto exe=payload()/L"BookmarkCutWorker.exe";
    wstring cmd=L"\""+exe.wstring()+L"\" "+std::to_wstring((UINT_PTR)p->player)+L" \""+p->request.wstring()+L"\"";
    STARTUPINFOW si{sizeof(si)};PROCESS_INFORMATION pi{};
    if (!CreateProcessW(exe.c_str(),cmd.data(),nullptr,nullptr,FALSE,CREATE_NO_WINDOW,nullptr,exe.parent_path().c_str(),&si,&pi)) {
        status(p,L"无法启动剪辑组件，请重新安装插件。");buttons(p);return;
    }
    CloseHandle(pi.hThread);p->job=pi.hProcess;p->reading=read;
    if(!read)status(p,L"正在导出片段…");
    buttons(p);
}
static void finish(Page* p) {
    CloseHandle(p->job);p->job=nullptr;
    auto l=replyLines(p->reply); HWND w=p->window;
    if (l.size()<2 || l[0]!=L"ok") status(p,l.size()>1?l[1]:L"剪辑组件未返回结果，请重试。");
    else if (!p->reading) status(p,L"已导出 "+l[1]);
    else if (l.size()>=4 && p->reportedSource==l[1]) {
        if(field(w,113).empty())SetDlgItemTextW(w,113,l[2].c_str());
        if(field(w,114).empty())SetDlgItemTextW(w,114,l[3].c_str());
    }
    buttons(p);
}
static void pollBookmarks(Page* p,bool force=false) {
    if(p->reopenDeadline)return;
    p->nextPoll=GetTickCount64()+500;
    // PotPlayer sends the UTF-8 path asynchronously through WM_COPYDATA.
    PostMessageW(p->player,WM_USER,0x6020,(LPARAM)p->window);
    if(p->source!=p->reportedSource) {
        if(p->job || p->confirming)return;
        HWND w=p->window;
        bool reopen=!p->source.empty() && !p->reportedSource.empty() &&
                    !fileGroup(GetDlgItem(p->editor,3315),p->reportedSource);
        auto previousFolder=fs::path(p->source).parent_path();
        p->source=p->reportedSource;
        p->marks.clear();
        SetDlgItemTextW(w,110,p->source.c_str());
        SetDlgItemTextW(w,113,L"");SetDlgItemTextW(w,114,L"");
        if(field(w,117).empty() || fs::path(field(w,117))==previousFolder)
            SetDlgItemTextW(w,117,fs::path(p->source).parent_path().c_str());
        if(!p->source.empty()){
            if(p->initialRead){applyPreset(p,field(w,123));p->initialRead=false;}
            launch(p,true);
        }
        // PotPlayer binds an open editor to its original file. Keep the child page
        // and its edits while obtaining a fresh native tree for the new file.
        if(reopen && SetParent(w,HWND_MESSAGE)){
            GetWindowRect(p->editor,&p->previousFrame);
            RemovePropW(p->editor,pageProp);
            if(p->switcher){DestroyWindow(p->switcher);p->switcher=nullptr;}
            p->reopenDeadline=GetTickCount64()+5000;p->reopenPosted=false;
            PostMessageW(p->editor,WM_CLOSE,0,0);
            return;
        }
        force=true;
    }
    refreshMarks(p,force);
}
static void browse(Page* p) {
    IFileOpenDialog* dlg{};
    if (SUCCEEDED(CoCreateInstance(CLSID_FileOpenDialog,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&dlg)))) {
        DWORD opts{};dlg->GetOptions(&opts);dlg->SetOptions(opts|FOS_PICKFOLDERS|FOS_FORCEFILESYSTEM);
        IShellItem* item{};PWSTR path{};
        if (SUCCEEDED(dlg->Show(p->window)) && SUCCEEDED(dlg->GetResult(&item))) {
            if (SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH,&path))) {SetDlgItemTextW(p->window,117,path);CoTaskMemFree(path);}
            item->Release();
        }
        dlg->Release();
    }
}
static RECT childRect(HWND child,HWND parent) {
    RECT r{};GetWindowRect(child,&r);MapWindowPoints(nullptr,parent,(POINT*)&r,2);return r;
}
static void place(HWND child,HWND parent,int x,int y,int width,int height) {
    RECT old=childRect(child,parent);
    if(old.left!=x || old.top!=y || old.right-old.left!=width || old.bottom-old.top!=height)
        SetWindowPos(child,nullptr,x,y,width,height,SWP_NOZORDER|SWP_NOACTIVATE);
}
static void position(Page* p,bool first) {
    HWND w=p->window,editor=p->editor;
    RECT minimum{0,0,316,276}, margin{0,0,10,5};
    MapDialogRect(w,&minimum);MapDialogRect(w,&margin);
    RECT area{};GetClientRect(editor,&area);
    int top=p->caption?childRect(p->caption,editor).bottom:0;
    int edge=p->caption?MulDiv(3,GetDpiForWindow(editor),96):0;
    if(first){
        RECT frame{};GetWindowRect(editor,&frame);
        int dx=max(0L,minimum.right+2*edge-area.right);
        int dy=max(0L,minimum.bottom+top+edge-area.bottom);
        if(dx || dy)SetWindowPos(editor,nullptr,0,0,frame.right-frame.left+dx,frame.bottom-frame.top+dy,
                                 SWP_NOMOVE|SWP_NOZORDER|SWP_NOACTIVATE);
        GetClientRect(editor,&area);
    }
    place(w,editor,edge,top,max(1L,area.right-2*edge),max(1L,area.bottom-top-edge));
    // Match the action row in the original view, including after a host resize.
    HWND close=GetDlgItem(editor,IDOK);
    RECT row=close?childRect(close,editor):RECT{};
    if(row.bottom<=row.top || row.top<top || row.bottom>area.bottom){
        row.bottom=area.bottom-edge-margin.bottom;
        row.top=row.bottom-GetSystemMetricsForDpi(SM_CYMENUSIZE,GetDpiForWindow(editor));
    }
    RECT body{};GetClientRect(w,&body);
    RECT layout{body.right,body.bottom,row.top-top,row.bottom-top};
    bool changed=first || !EqualRect(&layout,&p->footerLayout);
    // Leave the host's original footer visible in the gaps between our buttons.
    HRGN form=changed?CreateRectRgn(0,0,body.right,max(0L,row.top-top-margin.bottom)):nullptr;
    for(int id:{120,158,159,121}){
        HWND button=GetDlgItem(w,id);RECT r=childRect(button,w);
        r.top=row.top-top;r.bottom=row.bottom-top;
        place(button,w,r.left,r.top,r.right-r.left,r.bottom-r.top);
        if(form){HRGN part=CreateRectRgnIndirect(&r);CombineRgn(form,form,part,RGN_OR);DeleteObject(part);}
    }
    if(form){
        if(SetWindowRgn(w,form,TRUE))p->footerLayout=layout;
        else DeleteObject(form);
    }
    if(p->switcher){
        RECT size{0,0,46,14};MapDialogRect(w,&size);
        place(p->switcher,editor,edge+margin.right,row.top,size.right,row.bottom-row.top);
        place(GetDlgItem(p->switcher,160),p->switcher,0,0,size.right,row.bottom-row.top);
    }
}
static void alignFields(HWND w) {
    HDC dc=GetDC(w);
    auto oldFont=SelectObject(dc,(HFONT)SendMessageW(w,WM_GETFONT,0,0));
    TEXTMETRICW tm{};GetTextMetricsW(dc,&tm);SelectObject(dc,oldFont);ReleaseDC(w,dc);
    for(int id:comboIds){
        SendDlgItemMessageW(w,id,CB_SETITEMHEIGHT,0,tm.tmHeight+tm.tmHeight/4);
        SendDlgItemMessageW(w,id,CB_SETITEMHEIGHT,(WPARAM)-1,tm.tmHeight);
    }
    COMBOBOXINFO preset{sizeof(preset)};
    if(GetComboBoxInfo(GetDlgItem(w,123),&preset)){
        SetWindowLongPtrW(preset.hwndItem,GWL_STYLE,GetWindowLongPtrW(preset.hwndItem,GWL_STYLE)|ES_CENTER);
        int arrow=preset.rcButton.right-preset.rcButton.left;
        SendMessageW(preset.hwndItem,EM_SETMARGINS,EC_LEFTMARGIN|EC_RIGHTMARGIN,MAKELPARAM(arrow+2,2));
    }
    // A combo's resource height includes its drop-down. Its closed window
    // gives us the single-line field height for the current font and DPI.
    RECT combo{};
    GetWindowRect(GetDlgItem(w,111),&combo);
    for(HWND item=GetWindow(w,GW_CHILD);item;item=GetWindow(item,GW_HWNDNEXT)){
        wchar_t cls[32]{};
        GetClassNameW(item,cls,32);
        int id=GetDlgCtrlID(item);
        bool inlineLabel=!wcscmp(cls,L"Static") && (GetWindowLongPtrW(item,GWL_STYLE)&SS_CENTERIMAGE)
                         && id!=110 && id!=131 && id!=132;
        if(!inlineLabel && wcscmp(cls,L"Edit") && id!=118 && id!=124 && id!=125)continue;
        RECT rect{};GetWindowRect(item,&rect);
        SetWindowPos(item,nullptr,0,0,rect.right-rect.left,combo.bottom-combo.top,
                     SWP_NOMOVE|SWP_NOZORDER|SWP_NOACTIVATE);
    }
}
static INT_PTR CALLBACK viewSwitcher(HWND,UINT,WPARAM,LPARAM);
static void setNativeView(Page* p,bool native) {
    p->nativeView=native;
    for(auto child:p->nativeControls)
        if(GetParent(child)==p->editor)ShowWindow(child,native?SW_SHOWNA:SW_HIDE);
    ShowWindow(p->window,native?SW_HIDE:SW_SHOWNA);
    if(!native)SetWindowPos(p->window,HWND_TOP,0,0,0,0,SWP_NOACTIVATE|SWP_NOMOVE|SWP_NOSIZE);
    if(p->switcher){
        SetDlgItemTextW(p->switcher,160,native?L"返回剪辑":L"书签列表");
        SetWindowPos(p->switcher,HWND_TOP,0,0,0,0,SWP_SHOWWINDOW|SWP_NOACTIVATE|SWP_NOMOVE|SWP_NOSIZE);
    }
}
static COLORREF nativeColor(Page* p,UINT message,int reference,COLORREF fallback,COLORREF& text) {
    HDC dc=GetDC(p->editor);
    SetBkColor(dc,fallback);SetTextColor(dc,GetSysColor(COLOR_WINDOWTEXT));
    auto brush=(HBRUSH)SendMessageW(p->editor,message,(WPARAM)dc,(LPARAM)GetDlgItem(p->editor,reference));
    LOGBRUSH info{};COLORREF color=GetBkColor(dc);
    if(brush && GetObjectW(brush,sizeof(info),&info) && info.lbStyle==BS_SOLID)
        color=brush==GetStockObject(DC_BRUSH)?GetDCBrushColor(dc):info.lbColor;
    text=GetTextColor(dc);ReleaseDC(p->editor,dc);return color;
}
static void matchEditorStyle(Page* p) {
    p->bodyColor=nativeColor(p,WM_CTLCOLORSTATIC,3382,GetSysColor(COLOR_WINDOW),p->bodyText);
    p->inputColor=nativeColor(p,WM_CTLCOLOREDIT,3069,GetSysColor(COLOR_WINDOW),p->inputText);
    if(p->background)DeleteObject(p->background);
    if(p->input)DeleteObject(p->input);
    p->background=CreateSolidBrush(p->bodyColor);p->input=CreateSolidBrush(p->inputColor);
    HFONT font=(HFONT)SendDlgItemMessageW(p->editor,3382,WM_GETFONT,0,0);
    if(font){
        for(HWND c=GetWindow(p->window,GW_CHILD);c;c=GetWindow(c,GW_HWNDNEXT))
            SendMessageW(c,WM_SETFONT,(WPARAM)font,TRUE);
        if(p->switcher)SendDlgItemMessageW(p->switcher,160,WM_SETFONT,(WPARAM)font,TRUE);
    }
}
static void showPage(Page* p) {
    wchar_t title[96]{};LoadStringW(module,202,title,96);SetWindowTextW(p->editor,title);
    RECT iconSize{0,0,0,8};
    MapDialogRect(p->window,&iconSize);
    for(int which:{ICON_SMALL,ICON_BIG}){
        int size=iconSize.bottom*(which==ICON_BIG?2:1);
        auto icon=LoadImageW(module,MAKEINTRESOURCEW(201),IMAGE_ICON,size,size,LR_SHARED);
        if(icon){
            SendMessageW(p->editor,WM_SETICON,which,(LPARAM)icon);
            if(which==ICON_SMALL)SendDlgItemMessageW(p->window,132,STM_SETICON,(WPARAM)icon,0);
        }
    }
    p->caption=GetDlgItem(p->editor,90);
    p->nativeControls.clear();
    for(HWND child=GetWindow(p->editor,GW_CHILD);child;child=GetWindow(child,GW_HWNDNEXT))
        if(child!=p->caption && child!=p->window && (GetWindowLongPtrW(child,GWL_STYLE)&WS_VISIBLE))
            p->nativeControls.push_back(child);
    p->switcher=CreateDialogParamW(module,MAKEINTRESOURCEW(102),p->editor,viewSwitcher,(LPARAM)p);
    matchEditorStyle(p);
    alignFields(p->window);
    position(p,true);
    setNativeView(p,false);
    SetPropW(p->editor,pageProp,p->window);
}
static void paintCombo(Page* p,const DRAWITEMSTRUCT& item) {
    bool selected=(item.itemState&ODS_SELECTED)!=0;
    FillRect(item.hDC,&item.rcItem,selected?GetSysColorBrush(COLOR_HIGHLIGHT):p->input);
    RECT r=item.rcItem;
    if(item.itemID!=(UINT)-1){
        int count=(int)SendMessageW(item.hwndItem,CB_GETLBTEXTLEN,item.itemID,0);
        if(count>0){
            wstring label(count+1,0);
            SendMessageW(item.hwndItem,CB_GETLBTEXT,item.itemID,(LPARAM)label.data());
            SetBkMode(item.hDC,TRANSPARENT);
            SetTextColor(item.hDC,selected?GetSysColor(COLOR_HIGHLIGHTTEXT):p->inputText);
            InflateRect(&r,-2,0);
            if(item.itemState&ODS_COMBOBOXEDIT){
                // Center on the entire closed field when the label fits beside the arrow.
                RECT fieldRect{};GetClientRect(item.hwndItem,&fieldRect);
                SIZE textSize{};GetTextExtentPoint32W(item.hDC,label.c_str(),count,&textSize);
                int freeSpace=max(0L,r.right-r.left-textSize.cx);
                r.left+=std::clamp<LONG>(fieldRect.right-r.right-r.left,0L,freeSpace);
            }
            DrawTextW(item.hDC,label.c_str(),count,&r,DT_SINGLELINE|DT_VCENTER|DT_CENTER|DT_END_ELLIPSIS|DT_NOPREFIX);
        }
    }
    if((item.itemState&(ODS_FOCUS|ODS_NOFOCUSRECT))==ODS_FOCUS)DrawFocusRect(item.hDC,&item.rcItem);
}
static INT_PTR CALLBACK viewSwitcher(HWND w,UINT msg,WPARAM wp,LPARAM lp) {
    if(msg==WM_INITDIALOG){SetWindowLongPtrW(w,DWLP_USER,lp);return FALSE;}
    auto p=(Page*)GetWindowLongPtrW(w,DWLP_USER);
    if(msg==WM_COMMAND && LOWORD(wp)==160 && p && !p->reopenDeadline && !p->confirming &&
       (!p->job || p->reading)){
        setNativeView(p,!p->nativeView);
        if(!p->nativeView)pollBookmarks(p,true);
        return TRUE;
    }
    return FALSE;
}
static INT_PTR CALLBACK dialog(HWND w,UINT msg,WPARAM wp,LPARAM lp) {
    auto p=(Page*)GetWindowLongPtrW(w,DWLP_USER);
    if(msg==WM_INITDIALOG) {
        p=(Page*)lp;p->window=w;SetWindowLongPtrW(w,DWLP_USER,lp);
        SetDlgItemTextW(w,149,L"Copy 模式直接复制，起点可能提前到关键帧。");
        for(auto codec:{L"H.264",L"H.265"})SendDlgItemMessageW(w,151,CB_ADDSTRING,0,(LPARAM)codec);
        for(auto speed:{L"ultrafast",L"superfast",L"veryfast",L"faster",L"fast",L"medium",L"slow",L"slower",L"veryslow"})
            SendDlgItemMessageW(w,155,CB_ADDSTRING,0,(LPARAM)speed);
        setSelection(w,151,0);setSelection(w,155,2);
        SetDlgItemTextW(w,153,L"18");SetDlgItemTextW(w,157,L"192");
        SetDlgItemTextW(w,141,L"640");SetDlgItemTextW(w,146,L"15");
        for(int id:{141,143})SendDlgItemMessageW(w,id,0x1501,FALSE,(LPARAM)L"自动");
        SendDlgItemMessageW(w,126,CB_ADDSTRING,0,(LPARAM)L"Copy · 快速复制");
        SendDlgItemMessageW(w,126,CB_ADDSTRING,0,(LPARAM)L"精确 · 按帧截取");
        setSelection(w,126,0);fillFormats(p);reloadNames(p,readSetting(settingsKey,L"Active"),true);
        COMBOBOXINFO combo{sizeof(combo)};
        if(GetComboBoxInfo(GetDlgItem(w,123),&combo))
            SendMessageW(combo.hwndItem,0x1501,FALSE,(LPARAM)L"选择或输入预设名");
        showPage(p);SetTimer(w,1,140,nullptr);pollBookmarks(p,true);return TRUE;
    }
    if(!p) return FALSE;
    switch(msg) {
    case WM_DPICHANGED_AFTERPARENT:matchEditorStyle(p);alignFields(w);position(p,true);return FALSE;
    case WM_SYSCOLORCHANGE:matchEditorStyle(p);RedrawWindow(w,nullptr,nullptr,RDW_INVALIDATE|RDW_ERASE|RDW_ALLCHILDREN);return FALSE;
    case WM_COPYDATA:{
        auto data=(const COPYDATASTRUCT*)lp;
        if(!data || data->dwData!=0x6020 || data->cbData>131072)return FALSE;
        auto raw=(const char*)data->lpData;
        int n=raw?(int)strnlen_s(raw,data->cbData):0;
        int count=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,raw,n,nullptr,0);
        wstring path(count,0);
        if(count)MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,raw,n,path.data(),count);
        p->reportedSource=fs::path(path).is_absolute()?path:L"";
        return TRUE;
    }
    case WM_ERASEBKGND:{
        RECT area{};GetClientRect(w,&area);FillRect((HDC)wp,&area,p->background);
        return TRUE;
    }
    case WM_CTLCOLORDLG:return (INT_PTR)p->background;
    case WM_CTLCOLORSTATIC:
    case WM_CTLCOLOREDIT:
    case WM_CTLCOLORLISTBOX:{
        bool edit=msg!=WM_CTLCOLORSTATIC;
        auto dc=(HDC)wp;
        SetTextColor(dc,edit?p->inputText:p->bodyText);
        SetBkColor(dc,edit?p->inputColor:p->bodyColor);
        return (INT_PTR)(edit?p->input:p->background);
    }
    case WM_DRAWITEM:{
        auto& item=*(DRAWITEMSTRUCT*)lp;
        if(item.CtlType==ODT_COMBOBOX)paintCombo(p,item);
        else return FALSE;
        return TRUE;
    }
    case WM_TIMER:
        if(p->job && WaitForSingleObject(p->job,0)==WAIT_OBJECT_0) finish(p);
        if(!p->nativeView && GetTickCount64()>=p->nextPoll)pollBookmarks(p);
        if(!p->reopenDeadline)position(p,false);return TRUE;
    case WM_COMMAND:
        switch(LOWORD(wp)) {
        case 2: if(!p->job)PostMessageW(p->editor,WM_CLOSE,0,0);break;
        case 123:if(HIWORD(wp)==CBN_SELCHANGE){
            int i=selection(w,123);if(i<0)break;
            int n=(int)SendDlgItemMessageW(w,123,CB_GETLBTEXTLEN,i,0);
            if(n<0)break;wstring name(n+1,0);SendDlgItemMessageW(w,123,CB_GETLBTEXT,i,(LPARAM)name.data());
            name.resize(n);applyPreset(p,name);writeSetting(settingsKey,L"Active",name);status(p,L"已应用预设："+name);
        }break;
        case 124:savePreset(p);break;
        case 125:{
            auto name=field(w,123);if(name.empty() || readSetting(profilesKey,name).empty())break;
            if(MessageBoxW(w,(L"删除预设“"+name+L"”？").c_str(),L"Tuan Mark Cutter",MB_YESNO|MB_DEFBUTTON2)!=IDYES)break;
            if(RegDeleteKeyValueW(HKEY_CURRENT_USER,profilesKey,name.c_str())==ERROR_SUCCESS){
                writeSetting(settingsKey,L"Active",L"");reloadNames(p,L"");status(p,L"预设已删除。");
            }break;
        }
        case 126:if(HIWORD(wp)==CBN_SELCHANGE)fillFormats(p);break;
        case 127:if(HIWORD(wp)==CBN_SELCHANGE){p->formats[precise(p)]=selection(w,127);formatLayout(p);}break;
        case 118:browse(p);break;
        case 120:pollBookmarks(p,true);break;
        case 158:clearMarks(p);break;
        case 159:clearAllMarks(p);break;
        case 121:refreshMarks(p);if(p->source==p->reportedSource)launch(p,false);break;
        case 111:case 112:buttons(p);break;
        }
        return TRUE;
    case WM_DESTROY:
        if(GetPropW(p->editor,pageProp)==w)RemovePropW(p->editor,pageProp);return TRUE;
    }
    return FALSE;
}
static BOOL CALLBACK findPlayer(HWND w,LPARAM lp) {
    DWORD pid{};GetWindowThreadProcessId(w,&pid);wchar_t cls[80]{}; GetClassNameW(w,cls,80);
    if(pid==GetCurrentProcessId() && (!wcscmp(cls,L"PotPlayer") || !wcscmp(cls,L"PotPlayer64"))) {
        *(HWND*)lp=w;return FALSE;
    }
    return TRUE;
}
static HWND editorWindow() {
    HWND w=nullptr;
    while ((w=FindWindowExW(nullptr,w,L"#32770",nullptr))) {
        DWORD pid{};GetWindowThreadProcessId(w,&pid);
        if(pid!=GetCurrentProcessId() || !IsWindowVisible(w))continue;
        if(isBookmarkEditor(w))return w;
    }
    return nullptr;
}
static DWORD WINAPI run(void* mod) {
    CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    listenerThread=GetCurrentThreadId();
    UINT_PTR timer=SetTimer(nullptr,0,200,nullptr);
    {
        std::unique_ptr<Page> page;
        MSG msg{};
        while(!stopping && GetMessageW(&msg,nullptr,0,0)>0) {
            if(msg.message==WM_HOTKEY && msg.wParam==1 && HIWORD(msg.lParam)=='M' &&
               LOWORD(msg.lParam)==(MOD_CONTROL|MOD_ALT)) {
                HWND active=GetForegroundWindow(),player{};DWORD pid{};GetWindowThreadProcessId(active,&pid);
                // The foreground window may be null during activation transitions.
                if(!active || pid==GetCurrentProcessId()){
                    if(page && page->nativeView && !page->reopenDeadline){
                        setNativeView(page.get(),false);pollBookmarks(page.get(),true);
                    }else if(!page){EnumWindows(findPlayer,(LPARAM)&player);
                        if(player)PostMessageW(player,WM_COMMAND,10330,0);}
                }
            } else if(msg.message==WM_TIMER && !msg.hwnd) {
                HWND active=GetForegroundWindow();DWORD pid{};GetWindowThreadProcessId(active,&pid);
                if(pid==GetCurrentProcessId() && !shortcutReady)
                    shortcutReady=RegisterHotKey(nullptr,1,MOD_CONTROL|MOD_ALT|MOD_NOREPEAT,'M')!=FALSE;
                else if(pid!=GetCurrentProcessId() && shortcutReady){UnregisterHotKey(nullptr,1);shortcutReady=false;}
                if(page && page->reopenDeadline){
                    if(!IsWindow(page->editor) && !page->reopenPosted){
                        page->reopenPosted=true;
                        PostMessageW(page->player,WM_COMMAND,10330,0);
                    }
                    HWND fresh=page->reopenPosted?editorWindow():nullptr;
                    if(fresh && SetParent(page->window,fresh)){
                        page->editor=fresh;page->reopenDeadline=0;
                        auto r=page->previousFrame;
                        SetWindowPos(fresh,nullptr,r.left,r.top,r.right-r.left,r.bottom-r.top,SWP_NOZORDER|SWP_NOACTIVATE);
                        showPage(page.get());refreshMarks(page.get(),true);
                    }else if(GetTickCount64()>=page->reopenDeadline){
                        DestroyWindow(page->window);page.reset();
                    }
                    continue;
                }
                if(page && (!IsWindow(page->window) || GetPropW(page->editor,pageProp)!=page->window)) {
                    if(page->job && WaitForSingleObject(page->job,0)==WAIT_TIMEOUT)continue;
                    if(IsWindow(page->window))DestroyWindow(page->window);
                    page.reset();
                }
                HWND editor=page?nullptr:editorWindow();
                if(!editor)continue;
                auto next=std::make_unique<Page>();
                next->editor=editor;EnumWindows(findPlayer,(LPARAM)&next->player);
                wchar_t dir[MAX_PATH+1],tmp[MAX_PATH+1];
                if(!next->player || !GetTempPathW(MAX_PATH,dir) || !GetTempFileNameW(dir,L"BKC",0,tmp))continue;
                next->request=tmp;next->reply=next->request;next->reply.replace_extension(L".reply");
                if(CreateDialogParamW(module,MAKEINTRESOURCEW(101),editor,dialog,(LPARAM)next.get()))page=std::move(next);
            } else if(!page || !IsWindowVisible(page->window) || !IsDialogMessageW(page->window,&msg)){
                TranslateMessage(&msg);DispatchMessageW(&msg);
            }
        }
        if(page && IsWindow(page->window) && GetPropW(page->editor,pageProp)==page->window)
            setNativeView(page.get(),true);
        if(page && IsWindow(page->switcher))DestroyWindow(page->switcher);
        if(page && IsWindow(page->window))DestroyWindow(page->window);
    }
    if(shortcutReady){UnregisterHotKey(nullptr,1);shortcutReady=false;}
    KillTimer(nullptr,timer);listenerThread=0;
    CoUninitialize();InterlockedExchange(&listening,0);
    FreeLibraryAndExitThread((HMODULE)mod,0);
}
extern "C" int __stdcall EnableBookmarkPage() {
    if(InterlockedCompareExchange(&listening,1,0)!=0){InterlockedExchange(&stopping,0);return 1;}
    InterlockedExchange(&stopping,0);
    HMODULE ref{};GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,(LPCWSTR)&EnableBookmarkPage,&ref);
    HANDLE t=CreateThread(nullptr,0,run,ref,0,nullptr);
    if(!t) {InterlockedExchange(&listening,0);FreeLibrary(ref);return 0;}
    CloseHandle(t);return 1;
}
extern "C" int __stdcall DisableBookmarkPage(){
    InterlockedExchange(&stopping,1);if(listenerThread)PostThreadMessageW(listenerThread,WM_NULL,0,0);return 1;
}
BOOL WINAPI DllMain(HINSTANCE h,DWORD reason,LPVOID) {
    if(reason==DLL_PROCESS_ATTACH){module=h;DisableThreadLibraryCalls(h);}return TRUE;
}

