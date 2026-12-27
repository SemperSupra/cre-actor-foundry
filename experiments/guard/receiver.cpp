// Ephemeral hosted Windows runner only. Target the fixture's own blank window.
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <cstdio>
#include <set>
static std::set<unsigned> active, moved;
static unsigned peak, released, errors;
LRESULT CALLBACK record(HWND w,UINT m,WPARAM wp,LPARAM lp) {
 if (m==WM_POINTERDOWN || m==WM_POINTERUP || m==WM_POINTERUPDATE) {
  unsigned id=GET_POINTERID_WPARAM(wp);
  POINTER_INFO p{};
  if(!GetPointerInfo(id,&p)||p.pointerType!=PT_TOUCH) return 0;
  if(p.pointerFlags & POINTER_FLAG_CANCELED) ++errors;
  if(m==WM_POINTERDOWN) {
   if(!active.insert(id).second) ++errors;
   if(active.size()>peak)peak=active.size();
  } else if(m==WM_POINTERUPDATE && active.count(id) && p.ptPixelLocation.y>=300) moved.insert(id);
  else if(m==WM_POINTERUP) {if(!active.erase(id)) ++errors; ++released;}
  return 0;
 }
 return DefWindowProcW(w,m,wp,lp);
}
void drain() {
 MSG msg;
 for(int k=0;k<4;k++){
  while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)) DispatchMessageW(&msg);
  Sleep(5);
 }
}
int main(){
 if(!GetEnvironmentVariableW(L"GITHUB_ACTIONS",nullptr,0))return 2;
 SetProcessDPIAware();
 WNDCLASSW c{}; c.lpfnWndProc=record;c.lpszClassName=L"SyntheticTouchOnly";c.hInstance=GetModuleHandleW(nullptr);
 if(!RegisterClassW(&c))return 3;
 HWND w=CreateWindowExW(0,c.lpszClassName,L"Synthetic contact receiver",WS_POPUP|WS_VISIBLE,20,20,600,420,nullptr,nullptr,c.hInstance,nullptr);
 if(!w||!InitializeTouchInjection(10,TOUCH_FEEDBACK_NONE)){printf("setup %lu\n",GetLastError());return 4;}

 drain();
 for(unsigned n:{10u,5u,2u,1u}){
  moved.clear();peak=released=errors=0;
  POINTER_TOUCH_INFO t[10]{};
  for(unsigned step=1;step<=n+6;step++){
   unsigned phase=step>n?step-n:0;
   unsigned count=phase?n:step;
   for(unsigned i=0;i<count;i++){
    auto &p=t[i].pointerInfo;p.pointerType=PT_TOUCH;p.pointerId=i;
    p.ptPixelLocation={LONG(70+50*i),LONG(220+20*(phase>5?5:phase))};
    if(WindowFromPoint(p.ptPixelLocation)!=w){puts("No isolated window at test coordinate");return 5;}
    p.pointerFlags=phase==6?POINTER_FLAG_UP:(POINTER_FLAG_INRANGE|POINTER_FLAG_INCONTACT|((phase||i+1<count)?POINTER_FLAG_UPDATE:POINTER_FLAG_DOWN));
   }
   for(int retry=0;!InjectTouchInput(count,t);++retry){
    DWORD err=GetLastError();
    if(err!=ERROR_TIMEOUT||retry>=4){printf("fixture phase %u error %lu\n",phase,err);return 6;}
    Sleep(12);
   }
   drain();
   printf("frame=%u active=%zu moved=%zu\n",step,active.size(),moved.size());
  }
  for(int wait=0;wait<20 && released<n;wait++)drain();
  printf("requested=%u peak=%u moved=%zu released=%u held=%zu errors=%u\n",n,peak,moved.size(),released,active.size(),errors);
  if(peak!=n||moved.size()!=n||released!=n||!active.empty()||errors)return 7;
 }
 DestroyWindow(w);
}