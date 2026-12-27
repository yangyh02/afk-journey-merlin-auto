using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("AJA · 启程助手")]
[assembly: System.Reflection.AssemblyProduct("AFK Journey Assistant")]

class AJA {
    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string script = Path.Combine(root, "launch.py");
        string local = Path.Combine(root, @"config\python.local");
        try {
            string[] candidates = {
                Path.Combine(root, @"runtime\pythonw.exe"),
                Path.Combine(root, @".venv\Scripts\pythonw.exe"),
                File.Exists(local) ? File.ReadAllText(local).Trim() : ""
            };
            string python = Array.Find(candidates, File.Exists) ?? "pythonw.exe";
            if (!File.Exists(script)) throw new FileNotFoundException("找不到 launch.py，请将启动器放在项目根目录。");
            Process.Start(new ProcessStartInfo(python, "\"" + script + "\"") {
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true
            });
        } catch (Exception error) {
            MessageBox.Show(error.Message, "AJA", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
