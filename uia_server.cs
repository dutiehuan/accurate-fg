using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;
using AE = System.Windows.Automation.AutomationElement;

static class UiaServer
{
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    static extern IntPtr FindWindow(string cls, string name);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("dwmapi.dll")] static extern int DwmFlush();
    [DllImport("shcore.dll")] static extern int SetProcessDpiAwareness(int awareness);
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    static readonly string[] OverflowClasses = {
        "TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow"
    };

    static IntPtr Overflow()
    {
        foreach (var cls in OverflowClasses) {
            IntPtr h = FindWindow(cls, null);
            if (h != IntPtr.Zero && IsWindowVisible(h)) return h;
        }
        return IntPtr.Zero;
    }

    // Only retain the shell toggle itself. Target coordinates are never cached.
    static AE toggle;
    static readonly string[] ToggleNames = {"显示隐藏的图标", "显示隐藏图标", "Show hidden icons"};
    static bool ToggleOverflow(IntPtr taskbar, bool open)
    {
        try {
            if (toggle != null && (toggle.Current.IsOffscreen ||
                    Array.IndexOf(ToggleNames, toggle.Current.Name) == -1)) toggle = null;
        } catch (ElementNotAvailableException) { toggle=null; }
        if (toggle == null) {
            var cond = new AndCondition(
                new PropertyCondition(AE.ControlTypeProperty, ControlType.Button),
                new OrCondition(
                    new PropertyCondition(AE.NameProperty, ToggleNames[0]),
                    new PropertyCondition(AE.NameProperty, ToggleNames[1]),
                    new PropertyCondition(AE.NameProperty, ToggleNames[2])));
            var buttons = AE.FromHandle(taskbar).FindAll(TreeScope.Descendants, cond);
            if (buttons.Count != 1) return false;
            toggle = buttons[0];
        }
        object pattern;
        if (!toggle.TryGetCurrentPattern(InvokePattern.Pattern, out pattern))
            return false;
        if ((Overflow() == IntPtr.Zero) == open) ((InvokePattern)pattern).Invoke();
        return true;
    }

    sealed class Hit
    {
        public string name, type, match;
        public int[] rect, center;
        public long hwnd;
        internal AE element;
        public void SetRect(System.Windows.Rect r)
        {
            int x=(int)r.X, y=(int)r.Y, w=(int)r.Width, ht=(int)r.Height;
            rect=new[]{x,y,w,ht};
            center=new[]{x+w/2,y+ht/2};
        }
    }

    static void PollDelay(Stopwatch timer, long last)
    {
        // Count time spent inside UIA towards the 50 ms polling interval.
        int remaining = (int)(last + 50 - timer.ElapsedMilliseconds);
        if (remaining > 0) Thread.Sleep(remaining);
    }

    static bool Stable(Hit hit, Stopwatch timer)
    {
        // XAML exposes the icon before its entrance animation finishes. During
        // the last few pixels, confirm the resting rectangle across DWM frames.
        bool settling = false;
        long last = timer.ElapsedMilliseconds;
        while (timer.ElapsedMilliseconds < 900) {
            if (settling) {
                while (timer.ElapsedMilliseconds - last < 20) {
                    long t = timer.ElapsedMilliseconds;
                    if (DwmFlush() != 0 || timer.ElapsedMilliseconds == t) {
                        PollDelay(timer, last);
                        break;
                    }
                }
            } else PollDelay(timer, last);
            last = timer.ElapsedMilliseconds;
            var r = hit.element.Current.BoundingRectangle;
            if (r.IsEmpty || r.Width < 1 || r.Height < 1) return false;
            var old = hit.rect;
            hit.SetRect(r);
            int delta = Math.Abs(old[0]-hit.rect[0]) + Math.Abs(old[1]-hit.rect[1]);
            if (delta == 0 && old[2]==hit.rect[2] && old[3]==hit.rect[3]) return true;
            settling = delta <= 12 && last >= 180;
        }
        return false;
    }

    static object Fail(string error) { return new { ok=false, error, count=0 }; }

    static object Search(string name, string scope, bool exact)
    {
        if (String.IsNullOrWhiteSpace(name)) return Fail("invalid_name");
        bool windows = scope == "windows";
        IntPtr h = IntPtr.Zero;
        if (!windows) {
            if (scope != "taskbar" && scope != "tray") return Fail("invalid_scope");
            h = FindWindow("Shell_TrayWnd", null);
            if (h == IntPtr.Zero) return Fail("taskbar_unavailable");
            if (scope == "tray") return Tray(h, name, exact);
        }
        return Matches(Scan(h, windows, name, exact));
    }

    static object Tray(IntPtr bar, string name, bool exact)
    {
        // Never toggle an already visible panel. Retry opening at most once.
        for (int attempt = 0; attempt < 2; ++attempt) {
            try {
                IntPtr panel = Overflow();
                if (panel != IntPtr.Zero) return Matches(Scan(panel, false, name, exact));
                if (!ToggleOverflow(bar, true)) {
                    toggle = null;
                    if (attempt == 0) { Thread.Sleep(50); continue; }
                    return Fail("overflow_unavailable");
                }
                var timer = Stopwatch.StartNew();
                do {
                    long last = timer.ElapsedMilliseconds;
                    panel = Overflow();
                    if (panel != IntPtr.Zero) {
                        var items = Scan(panel, false, name, exact);
                        if (items.Count > 1) return Matches(items);
                        if (items.Count == 1) {
                            if (Stable(items[0], timer) && panel == Overflow()) return Matches(items);
                            if (Overflow() != IntPtr.Zero) return Fail("uia_unstable");
                            break;
                        }
                    }
                    PollDelay(timer,last);
                } while (timer.ElapsedMilliseconds < 900);
                panel = Overflow();
                if (panel != IntPtr.Zero) return Matches(Scan(panel, false, name, exact));
            } catch (ElementNotAvailableException) {
                if (Overflow() != IntPtr.Zero || attempt == 1) throw;
            }
            toggle = null;
        }
        return Fail("overflow_timeout");
    }

    static int Score(string label, string name, bool exact)
    {
        if (label.Equals(name, StringComparison.OrdinalIgnoreCase)) return 3;
        if (exact) return 0;
        int offset = label.IndexOf(name, StringComparison.OrdinalIgnoreCase);
        return offset == 0 ? 2 : (offset > 0 ? 1 : 0);
    }

    static List<Hit> Scan(IntPtr h, bool windows, string name, bool exact)
    {
        var root = windows ? AE.RootElement : AE.FromHandle(h);
        var cache = new CacheRequest { TreeScope=TreeScope.Element,
                                       AutomationElementMode=AutomationElementMode.Full };
        cache.Add(AE.NameProperty);
        cache.Add(AE.BoundingRectangleProperty);
        cache.Add(AE.ControlTypeProperty);
        cache.Add(AE.IsOffscreenProperty);
        if (windows) cache.Add(AE.NativeWindowHandleProperty);
        int best = 0;
        var hits = new List<Hit>();
        using (cache.Activate()) {
            var items = root.FindAll(windows ? TreeScope.Children : TreeScope.Descendants, Condition.TrueCondition);
            foreach (AE el in items) {
                var c = el.Cached;
                string label = (c.Name ?? "").Trim();
                int score = Score(label, name, exact);
                if (score == 0 || score < best) continue;
                var r = c.BoundingRectangle;
                if (r.IsEmpty || r.Width < 1 || r.Height < 1 || c.IsOffscreen) continue;
                if (score > best) { hits.Clear(); best=score; }
                var hit = new Hit { name=label, type=c.ControlType.ProgrammaticName, element=el,
                                    match=score==3 ? "exact" : (score==2 ? "prefix" : "substring"),
                                    hwnd=windows ? c.NativeWindowHandle : h.ToInt64() };
                hit.SetRect(r);
                hits.Add(hit);
            }
        }
        return hits;
    }

    static object Matches(List<Hit> hits)
    {
        return new {ok=hits.Count==1, count=hits.Count, hits,
                    error=hits.Count==1 ? null : (hits.Count==0 ? "not_found" : "ambiguous")};
    }

    static void Serve(NamedPipeServerStream pipe, ref bool done)
    {
        var utf8 = new UTF8Encoding(false, true);
        using (var reader = new StreamReader(pipe, utf8, false, 4096, true))
        using (var writer = new StreamWriter(pipe, utf8, 4096, true)) {
            object result;
            try {
                var req = Json.Deserialize<Dictionary<string,object>>(reader.ReadLine());
                var op = (string)req["op"];
                if (op == "stop" || op == "ping") {
                    done = op == "stop";
                    result = new { ok=true, pid=Process.GetCurrentProcess().Id };
                } else if (op == "collapse") {
                    var h = FindWindow("Shell_TrayWnd", null);
                    result = new {ok = Overflow()==IntPtr.Zero || (h!=IntPtr.Zero && ToggleOverflow(h,false))};
                } else if (op == "find") {
                    result = Search((string)req["name"], (string)req["scope"], (bool)req["exact"]);
                } else result = Fail("invalid_request");
            } catch (ElementNotAvailableException) { result=Fail("uia_stale"); }
              catch (Exception) { result=Fail("uia_error"); }
            writer.WriteLine(Json.Serialize(result));
            writer.Flush();
            pipe.WaitForPipeDrain();
        }
    }

    [MTAThread]
    static int Main(string[] args)
    {
        SetProcessDpiAwareness(2);
        var access = new PipeSecurity();
        access.SetAccessRuleProtection(true, false);
        access.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.NetworkSid, null),
            PipeAccessRights.FullControl, AccessControlType.Deny));
        access.AddAccessRule(new PipeAccessRule(WindowsIdentity.GetCurrent().User,
            PipeAccessRights.FullControl, AccessControlType.Allow));
        try {
            using (var pipe = new NamedPipeServerStream(args[0], PipeDirection.InOut, 1,
                       PipeTransmissionMode.Byte, PipeOptions.None, 4096, 4096, access))
            using (var watchdog = new Timer(_ => Environment.Exit(0))) {
                bool done = false;
                while (!done) {
                    watchdog.Change(1800000, Timeout.Infinite);
                    pipe.WaitForConnection();
                    watchdog.Change(8000, Timeout.Infinite);
                    try { Serve(pipe, ref done); }
                    catch (IOException) { }
                    finally { if (pipe.IsConnected) pipe.Disconnect(); }
                }
            }
            return 0;
        } catch (IOException) { return 2; }
          catch (UnauthorizedAccessException) { return 3; }
    }
}
