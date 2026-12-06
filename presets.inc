// Presets belong to the Windows user. A single value stores one complete preset.
static const wchar_t profilesKey[]=L"Software\\Tuan Mark Cutter\\Presets";
static const wchar_t settingsKey[]=L"Software\\Tuan Mark Cutter";
static wstring readSetting(const wchar_t* key,const wstring& name) {
    DWORD size{};
    if(RegGetValueW(HKEY_CURRENT_USER,key,name.c_str(),RRF_RT_REG_SZ,nullptr,nullptr,&size)!=ERROR_SUCCESS)return {};
    wstring text(size/sizeof(wchar_t),L'\0');
    if(RegGetValueW(HKEY_CURRENT_USER,key,name.c_str(),RRF_RT_REG_SZ,nullptr,text.data(),&size)!=ERROR_SUCCESS)return {};
    text.resize(wcslen(text.c_str()));return text;
}
static bool writeSetting(const wchar_t* key,const wstring& name,const wstring& value) {
    return RegSetKeyValueW(HKEY_CURRENT_USER,key,name.c_str(),REG_SZ,value.c_str(),
                           (DWORD)((value.size()+1)*sizeof(wchar_t)))==ERROR_SUCCESS;
}
static bool precise(Page* p){return SendDlgItemMessageW(p->window,126,CB_GETCURSEL,0,0)==1;}
static int selection(HWND w,int id){return (int)SendDlgItemMessageW(w,id,CB_GETCURSEL,0,0);}
static void setSelection(HWND w,int id,int index){SendDlgItemMessageW(w,id,CB_SETCURSEL,index,0);}
static void formatLayout(Page* p){
    HWND w=p->window;
    bool gif=precise(p) && selection(w,127)==3;
    for(int id=140;id<=147;id++)
        ShowWindow(GetDlgItem(w,id),gif?SW_SHOWNA:SW_HIDE);
    for(int id=150;id<=157;id++)
        ShowWindow(GetDlgItem(w,id),precise(p) && !gif?SW_SHOWNA:SW_HIDE);
    ShowWindow(GetDlgItem(w,149),precise(p)?SW_HIDE:SW_SHOWNA);
    RedrawWindow(w,nullptr,nullptr,RDW_INVALIDATE|RDW_ERASE|RDW_ALLCHILDREN);
}
static void fillFormats(Page* p) {
    HWND w=p->window;
    SendDlgItemMessageW(w,127,CB_RESETCONTENT,0,0);
    if(!precise(p))SendDlgItemMessageW(w,127,CB_ADDSTRING,0,(LPARAM)L"跟随源文件");
    for(auto name:{L"MP4",L"MKV",L"MOV"})SendDlgItemMessageW(w,127,CB_ADDSTRING,0,(LPARAM)name);
    if(!precise(p))SendDlgItemMessageW(w,127,CB_ADDSTRING,0,(LPARAM)L"TS");
    else SendDlgItemMessageW(w,127,CB_ADDSTRING,0,(LPARAM)L"GIF");
    setSelection(w,127,p->formats[precise(p)]);
    formatLayout(p);
}
static std::vector<wstring> readPreset(const wstring& name,bool migrate=false) {
    std::wistringstream in(readSetting(profilesKey,name));
    std::vector<wstring> values;
    wstring line;
    while(std::getline(in,line))values.push_back(line);
    if(values.size()==6 || values.size()==9 || values.size()==13){
        // Earlier formats stored two naming tags immediately before the directory.
        values.erase(values.begin()+3,values.begin()+5);
        if(migrate){
            wstring data;
            for(const auto& value:values)data+=value+L"\n";
            writeSetting(profilesKey,name,data);
        }
    }
    return values;
}
static void reloadNames(Page* p,const wstring& selected,bool migrate=false){
    HWND w=p->window;
    SendDlgItemMessageW(w,123,CB_RESETCONTENT,0,0);
    HKEY key{};
    if(RegOpenKeyExW(HKEY_CURRENT_USER,profilesKey,0,KEY_QUERY_VALUE,&key)==ERROR_SUCCESS){
        std::vector<wstring> names;
        wchar_t name[256];DWORD count=256;
        for(DWORD i=0;RegEnumValueW(key,i,name,&count,nullptr,nullptr,nullptr,nullptr)==ERROR_SUCCESS;i++){
            names.emplace_back(name,count);count=256;
        }
        RegCloseKey(key);
        for(const auto& entry:names){
            if(migrate)readPreset(entry,true);
            SendDlgItemMessageW(w,123,CB_ADDSTRING,0,(LPARAM)entry.c_str());
        }
    }
    SetDlgItemTextW(w,123,selected.c_str());
}
static void applyPreset(Page* p,const wstring& name) {
    auto values=readPreset(name);
    if(values.size()!=4 && values.size()!=7 && values.size()!=11)return;
    HWND w=p->window;
    p->formats[0]=std::clamp(_wtoi(values[1].c_str()),0,4);
    p->formats[1]=std::clamp(_wtoi(values[2].c_str()),0,3);
    setSelection(w,126,values[0]==L"precise");fillFormats(p);
    wstring dir=values[3].empty()?fs::path(p->source).parent_path().wstring():values[3];
    SetDlgItemTextW(w,117,dir.c_str());
    SetDlgItemTextW(w,141,values.size()>=7?values[4].c_str():L"640");
    SetDlgItemTextW(w,143,values.size()>=7?values[5].c_str():L"");
    SetDlgItemTextW(w,146,values.size()>=7?values[6].c_str():L"15");
    bool video=values.size()==11;
    setSelection(w,151,video && values[7]==L"H.265");
    SetDlgItemTextW(w,153,video?values[8].c_str():L"18");
    int speed=(int)SendDlgItemMessageW(w,155,CB_FINDSTRINGEXACT,-1,(LPARAM)(video?values[9].c_str():L"veryfast"));
    setSelection(w,155,speed<0?2:speed);
    SetDlgItemTextW(w,157,video?values[10].c_str():L"192");
}
static bool validateVideo(Page* p) {
    if(!precise(p) || selection(p->window,127)==3)return true;
    for(int id:{153,157}){
        wstring s=field(p->window,id);
        if(s.empty() || s.size()>3 || s.find_first_not_of(L"0123456789")!=wstring::npos ||
           _wtoi(s.c_str())<(id==153?0:32) || _wtoi(s.c_str())>(id==153?51:512)){
            status(p,id==153?L"CRF 须为 0 至 51 的整数，数值越小画质越高。":L"AAC 音频码率须为 32 至 512 kbps 的整数。");
            return false;
        }
    }
    return true;
}
static void savePreset(Page* p) {
    HWND w=p->window;wstring name=field(w,123);
    if(name.find_first_not_of(L" \t")==wstring::npos){status(p,L"请先在预设框输入名称。");SetFocus(GetDlgItem(w,123));return;}
    if(name.size()>100){status(p,L"预设名称最多 100 个字符。");return;}
    if(!validateVideo(p))return;
    wstring dir=field(w,117);
    if(fs::path(dir)==fs::path(p->source).parent_path())dir.clear();
    wstring data=(precise(p)?wstring(L"precise"):wstring(L"copy"))+L"\n"+std::to_wstring(p->formats[0])+L"\n"+
        std::to_wstring(p->formats[1])+L"\n"+dir+L"\n"+
        field(w,141)+L"\n"+field(w,143)+L"\n"+field(w,146)+L"\n"+
        field(w,151)+L"\n"+field(w,153)+L"\n"+field(w,155)+L"\n"+field(w,157)+L"\n";
    if(!writeSetting(profilesKey,name,data)){status(p,L"预设保存失败。");return;}
    writeSetting(settingsKey,L"Active",name);reloadNames(p,name);status(p,L"已保存预设："+name);
}

