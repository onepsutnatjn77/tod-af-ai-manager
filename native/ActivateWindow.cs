// Bounded foreground handoff helper. Only HWND passed, no input/keys/network/state.
// Parent kills this process if it does not return promptly; OS releases joined input queues.
using System;
using System.Runtime.InteropServices;
using System.Threading;
class ActivateWindow {
 [StructLayout(LayoutKind.Sequential)] struct POINT { public int x,y; }
 [StructLayout(LayoutKind.Sequential)] struct MSG { public IntPtr hwnd; public uint message; public UIntPtr wParam; public IntPtr lParam; public uint time; public POINT pt; public uint priv; }
 [DllImport("user32.dll")] static extern bool PeekMessage(out MSG msg,IntPtr h,uint min,uint max,uint remove);
 [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
 [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a,uint b,bool attach);
 [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
 static int Main(string[] args) {
  long n;if(args.Length!=1||!long.TryParse(args[0],out n))return 2;
  IntPtr target=new IntPtr(n);MSG msg;PeekMessage(out msg,IntPtr.Zero,0,0,0);
  uint pid,ours=GetCurrentThreadId(),fg=GetWindowThreadProcessId(GetForegroundWindow(),out pid);bool attached=false;
  try {
   if(fg!=0&&fg!=ours)attached=AttachThreadInput(ours,fg,true);
   // Do not SetWindowPos/Show/BringToTop while attached. Request async activation ONLY.
   SetForegroundWindow(target);
  } finally {if(attached)AttachThreadInput(ours,fg,false);}
  for(int i=0;i<8&&GetForegroundWindow()!=target;i++)Thread.Sleep(15);
  bool ok=GetForegroundWindow()==target;Console.WriteLine(ok?"1":"0");return ok?0:1;
 }
}
