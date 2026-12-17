// Own Windows UI helper. No hooks, network, credentials, or input injection.
using System;
using System.Windows.Forms;
namespace AffinityAIManager.Native {
 public sealed class PassiveProgressForm : Form {
  protected override bool ShowWithoutActivation { get { return true; } }
  protected override CreateParams CreateParams {
   get { var p=base.CreateParams; p.ExStyle |= 0x08000000 | 0x00000080; return p; }
  }
  protected override void WndProc(ref Message m) {
   if(m.Msg==0x0021) { m.Result=new IntPtr(3); return; } // MA_NOACTIVATE
   base.WndProc(ref m);
  }
 }
}
