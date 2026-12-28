using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;

namespace GoldenReachLauncher
{
    internal sealed class GamepadSnapshot
    {
        public bool Connected;
        public string DeviceLabel;
        public string Backend;
        public bool SupportsRumble;
        public int XInputSlot = -1;

        // Нормализованные стики [-1..1] (Y вверх = +1), курки [0..1]
        public float Lx;
        public float Ly;
        public float Rx;
        public float Ry;
        public float Lt;
        public float Rt;

        public bool A;
        public bool B;
        public bool X;
        public bool Y;
        public bool LB;
        public bool RB;
        public bool Back;
        public bool Start;
        public bool L3;
        public bool R3;
        public bool DUp;
        public bool DDown;
        public bool DLeft;
        public bool DRight;
    }

    internal interface IInputEmitter
    {
        void KeyDown(ushort vk);
        void KeyUp(ushort vk);
        void MouseMove(int dx, int dy);
        void MouseButton(bool right, bool down);
    }

    internal sealed class Win32SendInputEmitter : IInputEmitter
    {
        private const uint INPUT_MOUSE = 0;
        private const uint INPUT_KEYBOARD = 1;
        private const uint KEYEVENTF_EXTENDEDKEY = 0x0001;
        private const uint KEYEVENTF_KEYUP = 0x0002;
        private const uint KEYEVENTF_SCANCODE = 0x0008;
        private const uint MOUSEEVENTF_MOVE = 0x0001;
        private const uint MOUSEEVENTF_LEFTDOWN = 0x0002;
        private const uint MOUSEEVENTF_LEFTUP = 0x0004;
        private const uint MOUSEEVENTF_RIGHTDOWN = 0x0008;
        private const uint MOUSEEVENTF_RIGHTUP = 0x0010;

        [StructLayout(LayoutKind.Sequential)]
        internal struct INPUT
        {
            public uint type;
            public InputUnion U;
        }

        [StructLayout(LayoutKind.Explicit)]
        internal struct InputUnion
        {
            [FieldOffset(0)] public MOUSEINPUT mi;
            [FieldOffset(0)] public KEYBDINPUT ki;
            [FieldOffset(0)] public HARDWAREINPUT hi;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct MOUSEINPUT
        {
            public int dx;
            public int dy;
            public uint mouseData;
            public uint dwFlags;
            public uint time;
            public IntPtr dwExtraInfo;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct KEYBDINPUT
        {
            public ushort wVk;
            public ushort wScan;
            public uint dwFlags;
            public uint time;
            public IntPtr dwExtraInfo;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct HARDWAREINPUT
        {
            public uint uMsg;
            public ushort wParamL;
            public ushort wParamH;
        }

        [DllImport("user32.dll", SetLastError = true)]
        private static extern uint SendInput(uint nInputs, INPUT[] pInputs, int cbSize);

        [DllImport("user32.dll")]
        private static extern uint MapVirtualKeyW(uint uCode, uint uMapType);

        internal static int StructSize
        {
            get { return Marshal.SizeOf(typeof(INPUT)); }
        }

        private static bool IsExtendedKey(ushort vk)
        {
            return vk == 0x25 || vk == 0x26 || vk == 0x27 || vk == 0x28 ||
                   vk == 0x21 || vk == 0x22 || vk == 0x23 || vk == 0x24 ||
                   vk == 0x2D || vk == 0x2E;
        }

        private static void SendKey(ushort vk, bool down)
        {
            ushort scan = (ushort)(MapVirtualKeyW(vk, 0) & 0xFF);
            uint flags = down ? 0u : KEYEVENTF_KEYUP;
            if (IsExtendedKey(vk)) flags |= KEYEVENTF_EXTENDEDKEY;

            var inp = new INPUT[1];
            inp[0].type = INPUT_KEYBOARD;
            inp[0].U.ki.wVk = vk;
            inp[0].U.ki.wScan = scan;
            inp[0].U.ki.dwFlags = flags;
            SendInput(1, inp, StructSize);
        }

        public void KeyDown(ushort vk) { SendKey(vk, true); }
        public void KeyUp(ushort vk) { SendKey(vk, false); }

        public void MouseMove(int dx, int dy)
        {
            if (dx == 0 && dy == 0) return;
            var inp = new INPUT[1];
            inp[0].type = INPUT_MOUSE;
            inp[0].U.mi.dx = dx;
            inp[0].U.mi.dy = dy;
            inp[0].U.mi.dwFlags = MOUSEEVENTF_MOVE;
            SendInput(1, inp, StructSize);
        }

        public void MouseButton(bool right, bool down)
        {
            var inp = new INPUT[1];
            inp[0].type = INPUT_MOUSE;
            inp[0].U.mi.dwFlags = right
                ? (down ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_RIGHTUP)
                : (down ? MOUSEEVENTF_LEFTDOWN : MOUSEEVENTF_LEFTUP);
            SendInput(1, inp, StructSize);
        }
    }

    internal sealed class GamepadBridge : IDisposable
    {
        // Win32 Virtual Keys (совпадают с controls.ini Золотого Предела)
        internal const ushort VK_TAB = 0x09;
        internal const ushort VK_RETURN = 0x0D;
        internal const ushort VK_SHIFT = 0x10;
        internal const ushort VK_CONTROL = 0x11;
        internal const ushort VK_ESCAPE = 0x1B;
        internal const ushort VK_SPACE = 0x20;
        internal const ushort VK_LEFT = 0x25;
        internal const ushort VK_UP = 0x26;
        internal const ushort VK_RIGHT = 0x27;
        internal const ushort VK_DOWN = 0x28;
        internal const ushort VK_1 = 0x31;
        internal const ushort VK_2 = 0x32;
        internal const ushort VK_3 = 0x33;
        internal const ushort VK_4 = 0x34;
        internal const ushort VK_A = 0x41;
        internal const ushort VK_D = 0x44;
        internal const ushort VK_E = 0x45;
        internal const ushort VK_Q = 0x51;
        internal const ushort VK_R = 0x52;
        internal const ushort VK_S = 0x53;
        internal const ushort VK_W = 0x57;
        internal const ushort VK_F1 = 0x70;
        internal const ushort VK_F2 = 0x71;
        internal const ushort VK_F5 = 0x74;
        internal const ushort VK_F9 = 0x78;
        internal const ushort VK_SCROLL = 0x91;

        // XInput native interop (динамическая загрузка xinput1_4 / 1_3 / 9_1_0)
        [StructLayout(LayoutKind.Sequential)]
        private struct XINPUT_GAMEPAD
        {
            public ushort wButtons;
            public byte bLeftTrigger;
            public byte bRightTrigger;
            public short sThumbLX;
            public short sThumbLY;
            public short sThumbRX;
            public short sThumbRY;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct XINPUT_STATE
        {
            public uint dwPacketNumber;
            public XINPUT_GAMEPAD Gamepad;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct XINPUT_VIBRATION
        {
            public ushort wLeftMotorSpeed;
            public ushort wRightMotorSpeed;
        }

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate uint XInputGetStateDelegate(uint dwUserIndex, ref XINPUT_STATE pState);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate uint XInputSetStateDelegate(uint dwUserIndex, ref XINPUT_VIBRATION pVibration);

        // WinMM Joystick interop (DualSense PS5, DualShock 4, любые USB HID геймпады без DS4Windows!)
        private const uint JOY_RETURNALL = 0x000000FF;

        [StructLayout(LayoutKind.Sequential)]
        internal struct JOYINFOEX
        {
            public uint dwSize;
            public uint dwFlags;
            public uint dwXpos;
            public uint dwYpos;
            public uint dwZpos;
            public uint dwRpos;
            public uint dwUpos;
            public uint dwVpos;
            public uint dwButtons;
            public uint dwButtonNumber;
            public uint dwPOV;
            public uint dwReserved1;
            public uint dwReserved2;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        internal struct JOYCAPSW
        {
            public ushort wMid;
            public ushort wPid;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
            public string szPname;
            public uint wXmin;
            public uint wXmax;
            public uint wYmin;
            public uint wYmax;
            public uint wZmin;
            public uint wZmax;
            public uint wNumButtons;
            public uint wPeriodMin;
            public uint wPeriodMax;
            public uint wRmin;
            public uint wRmax;
            public uint wUmin;
            public uint wUmax;
            public uint wVmin;
            public uint wVmax;
            public uint wCaps;
            public uint wMaxAxes;
            public uint wNumAxes;
            public uint wMaxButtons;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
            public string szRegKey;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)]
            public string szOEMVxD;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr LoadLibraryW(string lpLibFileName);

        [DllImport("kernel32.dll", CharSet = CharSet.Ansi, SetLastError = true)]
        private static extern IntPtr GetProcAddress(IntPtr hModule, string procName);

        [DllImport("winmm.dll")]
        private static extern uint joyGetNumDevs();

        [DllImport("winmm.dll")]
        private static extern uint joyGetPosEx(uint uJoyID, ref JOYINFOEX pji);

        [DllImport("winmm.dll", CharSet = CharSet.Unicode)]
        private static extern uint joyGetDevCapsW(UIntPtr uJoyID, ref JOYCAPSW pjc, uint cbjc);

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassNameW(IntPtr hWnd, System.Text.StringBuilder lpClassName, int nMaxCount);

        private readonly IInputEmitter _emitter;
        private readonly string _gameExePath;
        private XInputGetStateDelegate _xGetState;
        private XInputSetStateDelegate _xSetState;
        private Thread _thread;
        private volatile bool _stopRequested;
        private volatile bool _enabled;
        private volatile bool _vibrationEnabled = true;
        private volatile int _sensitivityPercent = 100;
        private volatile int _targetPid;
        private volatile bool _gameFocused;

        private readonly object _statusLock = new object();
        private string _connectedLabel = "";
        private bool _isConnected;

        // Внутреннее состояние транслятора
        private readonly HashSet<ushort> _heldKeys = new HashSet<ushort>();
        private bool _heldLmb;
        private bool _heldRmb;
        private bool _precisionMode;
        private bool _sprintToggle;
        private long _lastMoveTickMs;
        private float _mouseRemX;
        private float _mouseRemY;

        private bool _prevL3;
        private bool _prevR3;
        private bool _prevBack;
        private bool _backComboUsed;
        private bool _prevComboLB;
        private bool _prevComboRB;
        private bool _prevComboA;
        private bool _prevComboB;
        private bool _prevComboX;
        private bool _prevComboY;
        private bool _prevRt;
        private bool _prevX;

        private readonly Dictionary<ushort, long> _pulseReleases = new Dictionary<ushort, long>();
        private long _rumbleEndTickMs;
        private int _rumbleSlot = -1;
        private bool _rumbleActive;

        public GamepadBridge(string gameExePath, IInputEmitter emitter = null)
        {
            _gameExePath = gameExePath ?? "";
            _emitter = emitter ?? new Win32SendInputEmitter();
            InitXInput();
        }

        private void InitXInput()
        {
            string[] dlls = new[] { "xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll" };
            foreach (string dll in dlls)
            {
                IntPtr h = LoadLibraryW(dll);
                if (h == IntPtr.Zero) continue;
                IntPtr pGet = GetProcAddress(h, "XInputGetState");
                if (pGet == IntPtr.Zero) continue;
                _xGetState = (XInputGetStateDelegate)Marshal.GetDelegateForFunctionPointer(pGet, typeof(XInputGetStateDelegate));
                IntPtr pSet = GetProcAddress(h, "XInputSetState");
                if (pSet != IntPtr.Zero)
                    _xSetState = (XInputSetStateDelegate)Marshal.GetDelegateForFunctionPointer(pSet, typeof(XInputSetStateDelegate));
                return;
            }
        }

        public bool Enabled
        {
            get { return _enabled; }
            set { _enabled = value; }
        }

        public bool VibrationEnabled
        {
            get { return _vibrationEnabled; }
            set { _vibrationEnabled = value; }
        }

        public int SensitivityPercent
        {
            get { return _sensitivityPercent; }
            set { _sensitivityPercent = Math.Max(40, Math.Min(220, value)); }
        }

        public bool IsPrecisionMode
        {
            get { return _precisionMode; }
        }

        public bool IsGameFocused
        {
            get { return _gameFocused; }
        }

        public void SetTargetProcessId(int pid)
        {
            _targetPid = pid;
        }

        public Tuple<bool, string> GetConnectionStatus()
        {
            lock (_statusLock)
            {
                return Tuple.Create(_isConnected, _connectedLabel);
            }
        }

        public void Start()
        {
            if (_thread != null && _thread.IsAlive) return;
            _stopRequested = false;
            _thread = new Thread(PollLoop)
            {
                IsBackground = true,
                Name = "GoldenReachGamepadBridge",
            };
            _thread.Start();
        }

        public void Stop()
        {
            _stopRequested = true;
            if (_thread != null && _thread.IsAlive)
            {
                try { _thread.Join(500); } catch { }
            }
            ReleaseAllInputs();
            StopRumble();
        }

        public void Dispose()
        {
            Stop();
        }

        public GamepadSnapshot PollHardware()
        {
            // 1. Приоритет: XInput (Xbox / XInput / Steam Deck / DS4Windows)
            if (_xGetState != null)
            {
                for (uint i = 0; i < 4; i++)
                {
                    var st = new XINPUT_STATE();
                    if (_xGetState(i, ref st) == 0)
                        return FromXInput(st, (int)i);
                }
            }

            // 2. Прямой WinMM HID fallback (DualSense PS5, DualShock 4, любые USB-геймпады)
            uint count = Math.Min(16u, joyGetNumDevs());
            for (uint id = 0; id < count; id++)
            {
                var info = new JOYINFOEX();
                info.dwSize = (uint)Marshal.SizeOf(typeof(JOYINFOEX));
                info.dwFlags = JOY_RETURNALL;
                if (joyGetPosEx(id, ref info) != 0) continue;

                var caps = new JOYCAPSW();
                if (joyGetDevCapsW((UIntPtr)id, ref caps, (uint)Marshal.SizeOf(typeof(JOYCAPSW))) != 0)
                    continue;
                return FromWinMm(info, caps, (int)id);
            }

            return new GamepadSnapshot { Connected = false, DeviceLabel = "" };
        }

        private static float NormShort(short v)
        {
            if (v < 0) return Math.Max(-1f, v / 32768f);
            return Math.Min(1f, v / 32767f);
        }

        internal static GamepadSnapshot FromXInputRaw(
            ushort buttons, byte lt, byte rt, short lx, short ly, short rx, short ry, int slot)
        {
            return new GamepadSnapshot
            {
                Connected = true,
                Backend = "XInput",
                DeviceLabel = "Xbox / XInput #" + (slot + 1),
                SupportsRumble = true,
                XInputSlot = slot,
                Lx = NormShort(lx),
                Ly = NormShort(ly),
                Rx = NormShort(rx),
                Ry = NormShort(ry),
                Lt = lt / 255f,
                Rt = rt / 255f,
                DUp = (buttons & 0x0001) != 0,
                DDown = (buttons & 0x0002) != 0,
                DLeft = (buttons & 0x0004) != 0,
                DRight = (buttons & 0x0008) != 0,
                Start = (buttons & 0x0010) != 0,
                Back = (buttons & 0x0020) != 0,
                L3 = (buttons & 0x0040) != 0,
                R3 = (buttons & 0x0080) != 0,
                LB = (buttons & 0x0100) != 0,
                RB = (buttons & 0x0200) != 0,
                A = (buttons & 0x1000) != 0,
                B = (buttons & 0x2000) != 0,
                X = (buttons & 0x4000) != 0,
                Y = (buttons & 0x8000) != 0,
            };
        }

        private static GamepadSnapshot FromXInput(XINPUT_STATE st, int slot)
        {
            var g = st.Gamepad;
            return FromXInputRaw(g.wButtons, g.bLeftTrigger, g.bRightTrigger,
                g.sThumbLX, g.sThumbLY, g.sThumbRX, g.sThumbRY, slot);
        }

        private static float NormAxisSigned(uint val, uint minVal, uint maxVal)
        {
            if (maxVal <= minVal) return 0f;
            float t = (float)(val - minVal) / (float)(maxVal - minVal);
            return Math.Max(-1f, Math.Min(1f, t * 2f - 1f));
        }

        private static float NormAxis01(uint val, uint minVal, uint maxVal)
        {
            if (maxVal <= minVal) return 0f;
            float t = (float)(val - minVal) / (float)(maxVal - minVal);
            return Math.Max(0f, Math.Min(1f, t));
        }

        internal static GamepadSnapshot FromWinMm(JOYINFOEX info, JOYCAPSW caps, int id)
        {
            var snap = new GamepadSnapshot
            {
                Connected = true,
                Backend = "WinMM",
                SupportsRumble = false,
                XInputSlot = -1,
            };

            bool isSony = caps.wMid == 0x054C;
            if (isSony)
            {
                if (caps.wPid == 0x0CE6 || caps.wPid == 0x0DF2)
                    snap.DeviceLabel = "PlayStation DualSense (PS5)";
                else if (caps.wPid == 0x05C4 || caps.wPid == 0x09CC || caps.wPid == 0x0BA0)
                    snap.DeviceLabel = "PlayStation DualShock 4";
                else
                    snap.DeviceLabel = "PlayStation контроллер (HID)";
            }
            else
            {
                string nm = string.IsNullOrWhiteSpace(caps.szPname) ? ("USB-геймпад #" + (id + 1)) : caps.szPname.Trim();
                snap.DeviceLabel = nm + " (USB)";
            }

            snap.Lx = NormAxisSigned(info.dwXpos, caps.wXmin, caps.wXmax);
            snap.Ly = -NormAxisSigned(info.dwYpos, caps.wYmin, caps.wYmax);

            // Крестовина POV (0..35999, 65535 = центр)
            if (info.dwPOV < 36000)
            {
                uint pov = info.dwPOV;
                snap.DUp = (pov <= 4500 || pov >= 31500);
                snap.DRight = (pov >= 4500 && pov <= 13500);
                snap.DDown = (pov >= 13500 && pov <= 22500);
                snap.DLeft = (pov >= 22500 && pov <= 31500);
            }

            uint b = info.dwButtons;
            if (isSony)
            {
                snap.Rx = NormAxisSigned(info.dwZpos, caps.wZmin, caps.wZmax);
                snap.Ry = -NormAxisSigned(info.dwRpos, caps.wRmin, caps.wRmax);
                snap.X = (b & (1u << 0)) != 0;      // Square
                snap.A = (b & (1u << 1)) != 0;      // Cross
                snap.B = (b & (1u << 2)) != 0;      // Circle
                snap.Y = (b & (1u << 3)) != 0;      // Triangle
                snap.LB = (b & (1u << 4)) != 0;     // L1
                snap.RB = (b & (1u << 5)) != 0;     // R1
                bool l2Btn = (b & (1u << 6)) != 0;
                bool r2Btn = (b & (1u << 7)) != 0;
                snap.Lt = l2Btn ? 1f : NormAxis01(info.dwUpos, caps.wUmin, caps.wUmax);
                snap.Rt = r2Btn ? 1f : NormAxis01(info.dwVpos, caps.wVmin, caps.wVmax);
                snap.Back = (b & (1u << 8)) != 0 || (b & (1u << 13)) != 0; // Share/Create или Touchpad
                snap.Start = (b & (1u << 9)) != 0;  // Options
                snap.L3 = (b & (1u << 10)) != 0;
                snap.R3 = (b & (1u << 11)) != 0;
            }
            else
            {
                snap.Rx = NormAxisSigned(info.dwZpos, caps.wZmin, caps.wZmax);
                snap.Ry = -NormAxisSigned(info.dwRpos, caps.wRmin, caps.wRmax);
                snap.A = (b & (1u << 0)) != 0;
                snap.B = (b & (1u << 1)) != 0;
                snap.X = (b & (1u << 2)) != 0;
                snap.Y = (b & (1u << 3)) != 0;
                snap.LB = (b & (1u << 4)) != 0;
                snap.RB = (b & (1u << 5)) != 0;
                snap.Back = (b & (1u << 6)) != 0;
                snap.Start = (b & (1u << 7)) != 0;
                snap.L3 = (b & (1u << 8)) != 0;
                snap.R3 = (b & (1u << 9)) != 0;
                snap.Lt = (b & (1u << 10)) != 0 ? 1f : 0f;
                snap.Rt = (b & (1u << 11)) != 0 ? 1f : 0f;
            }
            return snap;
        }

        private bool CheckGameForeground()
        {
            IntPtr hwnd = GetForegroundWindow();
            if (hwnd == IntPtr.Zero) return false;

            uint pid;
            GetWindowThreadProcessId(hwnd, out pid);
            if (pid == 0) return false;

            int tracked = _targetPid;
            if (tracked > 0 && pid == (uint)tracked)
                return true;

            var cls = new System.Text.StringBuilder(64);
            if (GetClassNameW(hwnd, cls, cls.Capacity) > 0 &&
                string.Equals(cls.ToString(), "Seadogs v 1.0", StringComparison.OrdinalIgnoreCase))
                return true;

            try
            {
                using (Process p = Process.GetProcessById((int)pid))
                {
                    if (string.Equals(p.ProcessName, "ENGINE", StringComparison.OrdinalIgnoreCase))
                    {
                        if (string.IsNullOrEmpty(_gameExePath)) return true;
                        try
                        {
                            if (p.MainModule != null &&
                                string.Equals(p.MainModule.FileName, _gameExePath, StringComparison.OrdinalIgnoreCase))
                                return true;
                        }
                        catch { return true; }
                    }
                }
            }
            catch { }
            return false;
        }

        private void PollLoop()
        {
            var sw = Stopwatch.StartNew();
            long lastHwCheckMs = -1000;
            bool wasConnected = false;

            while (!_stopRequested)
            {
                long nowMs = sw.ElapsedMilliseconds;
                bool activeFocus = _enabled && CheckGameForeground();
                _gameFocused = activeFocus;

                // Когда игра в фокусе — опрашиваем 125 Гц; иначе раз в 350 мс для индикатора в лаунчере
                if (!activeFocus && (nowMs - lastHwCheckMs) < 350)
                {
                    ReleaseAllInputs();
                    StopRumble();
                    Thread.Sleep(25);
                    continue;
                }

                lastHwCheckMs = nowMs;
                GamepadSnapshot snap = PollHardware();

                lock (_statusLock)
                {
                    _isConnected = snap.Connected;
                    _connectedLabel = snap.Connected ? snap.DeviceLabel : "";
                }

                if (!activeFocus || !snap.Connected)
                {
                    if (wasConnected || _heldKeys.Count > 0 || _heldLmb || _heldRmb)
                    {
                        ReleaseAllInputs();
                        StopRumble();
                    }
                    wasConnected = snap.Connected;
                    Thread.Sleep(activeFocus ? 20 : 40);
                    continue;
                }

                wasConnected = true;
                ProcessSnapshot(snap, nowMs);
                UpdateRumble(nowMs);
                Thread.Sleep(8);
            }

            ReleaseAllInputs();
            StopRumble();
        }

        internal void ProcessSnapshot(GamepadSnapshot s, long nowMs)
        {
            // 1. Завершаем активные короткие импульсы (F1, F5, F9, Enter, Q, Ctrl, ScrollLock)
            if (_pulseReleases.Count > 0)
            {
                var toEnd = new List<ushort>();
                foreach (var kv in _pulseReleases)
                {
                    if (nowMs >= kv.Value) toEnd.Add(kv.Key);
                }
                foreach (ushort vk in toEnd)
                {
                    _pulseReleases.Remove(vk);
                    SetKeyHeld(vk, false);
                }
            }

            // 2. Левый стик -> WASD (движение / штурвал и паруса) + L3 toggle бега
            const float moveThresh = 0.36f;
            bool w = s.Ly > moveThresh;
            bool down = s.Ly < -moveThresh;
            bool a = s.Lx < -moveThresh;
            bool d = s.Lx > moveThresh;
            bool moving = w || down || a || d;

            if (moving) _lastMoveTickMs = nowMs;
            else if (_sprintToggle && (nowMs - _lastMoveTickMs) > 260) _sprintToggle = false;

            if (s.L3 && !_prevL3)
                _sprintToggle = !_sprintToggle;
            _prevL3 = s.L3;

            SetKeyHeld(VK_W, w);
            SetKeyHeld(VK_S, down);
            SetKeyHeld(VK_A, a);
            SetKeyHeld(VK_D, d);
            SetKeyHeld(VK_SHIFT, _sprintToggle && moving);

            // 3. Правый стик -> плавный курсор мыши / поворот камеры (квадратичная кривая + R3 точность)
            if (s.R3 && !_prevR3)
            {
                _precisionMode = !_precisionMode;
                TriggerRumble(s, 9000, 14000, 45, nowMs);
            }
            _prevR3 = s.R3;

            float rx = s.Rx;
            float ry = s.Ry;
            float mag = (float)Math.Sqrt(rx * rx + ry * ry);
            const float dz = 0.18f;
            if (mag > dz)
            {
                float norm = Math.Min(1f, (mag - dz) / (1f - dz));
                float curve = 0.25f * norm + 0.75f * norm * norm;
                float speed = 15.5f * (_sensitivityPercent / 100f) * (_precisionMode ? 0.42f : 1.0f);
                float dx = (rx / mag) * curve * speed;
                float dy = -(ry / mag) * curve * speed;
                _mouseRemX += dx;
                _mouseRemY += dy;
                int ix = (int)Math.Truncate(_mouseRemX);
                int iy = (int)Math.Truncate(_mouseRemY);
                if (ix != 0 || iy != 0)
                {
                    _mouseRemX -= ix;
                    _mouseRemY -= iy;
                    _emitter.MouseMove(ix, iy);
                }
            }
            else
            {
                _mouseRemX = 0f;
                _mouseRemY = 0f;
            }

            // 4. Курки RT (R2) -> ЛКМ (клик, удар, выстрел) и LT (L2) -> ПКМ (прицел, блок, стрелки с D-Pad)
            bool rt = s.Rt > 0.35f;
            bool lt = s.Lt > 0.35f;

            // Если зажат LT + нажата крестовина — используем крестовину как стрелки без зажатия ПКМ
            bool dpadAny = s.DUp || s.DDown || s.DLeft || s.DRight;
            bool ltAsModifier = lt && dpadAny;

            if (rt && !_prevRt)
                TriggerRumble(s, 18000, 26000, 65, nowMs);
            _prevRt = rt;

            SetMouseHeld(false, rt);
            SetMouseHeld(true, lt && !ltAsModifier);

            // 5. Крестовина: обычная = 1..4 (снаряды), с LT = стрелки Up/Down/Left/Right
            SetKeyHeld(VK_1, s.DUp && !lt);
            SetKeyHeld(VK_2, s.DRight && !lt);
            SetKeyHeld(VK_3, s.DDown && !lt);
            SetKeyHeld(VK_4, s.DLeft && !lt);

            SetKeyHeld(VK_UP, s.DUp && lt);
            SetKeyHeld(VK_RIGHT, s.DRight && lt);
            SetKeyHeld(VK_DOWN, s.DDown && lt);
            SetKeyHeld(VK_LEFT, s.DLeft && lt);

            // 6. Умная кнопка Back (Select / Share): одиночное нажатие = F1, с удержанием = комбо!
            if (s.Back)
            {
                if (!_prevBack)
                    _backComboUsed = false;

                if (s.LB && !_prevComboLB) { PulseKey(VK_F5, 95, nowMs); _backComboUsed = true; TriggerRumble(s, 22000, 22000, 110, nowMs); }
                if (s.RB && !_prevComboRB) { PulseKey(VK_F9, 95, nowMs); _backComboUsed = true; }
                if (s.A && !_prevComboA) { PulseKey(VK_RETURN, 85, nowMs); _backComboUsed = true; }
                if (s.X && !_prevComboX) { PulseKey(VK_Q, 85, nowMs); _backComboUsed = true; }
                if (s.Y && !_prevComboY) { PulseKey(VK_CONTROL, 95, nowMs); _backComboUsed = true; }
                if (s.B && !_prevComboB) { PulseKey(VK_SCROLL, 85, nowMs); _backComboUsed = true; }

                _prevComboLB = s.LB;
                _prevComboRB = s.RB;
                _prevComboA = s.A;
                _prevComboB = s.B;
                _prevComboX = s.X;
                _prevComboY = s.Y;

                // Пока Back зажат, обычные действия кнопок A/B/X/Y/LB/RB подавляем
                SetKeyHeld(VK_E, false);
                SetKeyHeld(VK_ESCAPE, s.Start);
                SetKeyHeld(VK_SPACE, false);
                SetKeyHeld(VK_F2, false);
                SetKeyHeld(VK_TAB, false);
                SetKeyHeld(VK_R, false);
            }
            else
            {
                if (_prevBack && !_backComboUsed)
                    PulseKey(VK_F1, 95, nowMs);

                _prevComboLB = _prevComboRB = _prevComboA = _prevComboB = _prevComboX = _prevComboY = false;

                if (s.X && !_prevX)
                    TriggerRumble(s, 24000, 16000, 80, nowMs);
                _prevX = s.X;

                SetKeyHeld(VK_E, s.A);
                SetKeyHeld(VK_ESCAPE, s.B || s.Start);
                SetKeyHeld(VK_SPACE, s.X);
                SetKeyHeld(VK_F2, s.Y);
                SetKeyHeld(VK_TAB, s.LB);
                SetKeyHeld(VK_R, s.RB);
            }
            _prevBack = s.Back;
        }

        private void PulseKey(ushort vk, int durationMs, long nowMs)
        {
            SetKeyHeld(vk, true);
            _pulseReleases[vk] = nowMs + durationMs;
        }

        private void SetKeyHeld(ushort vk, bool wantDown)
        {
            if (!wantDown && _pulseReleases.ContainsKey(vk))
                return;
            bool isDown = _heldKeys.Contains(vk);
            if (wantDown && !isDown)
            {
                _heldKeys.Add(vk);
                _emitter.KeyDown(vk);
            }
            else if (!wantDown && isDown)
            {
                _heldKeys.Remove(vk);
                _emitter.KeyUp(vk);
            }
        }

        private void SetMouseHeld(bool right, bool wantDown)
        {
            if (right)
            {
                if (wantDown != _heldRmb)
                {
                    _heldRmb = wantDown;
                    _emitter.MouseButton(true, wantDown);
                }
            }
            else
            {
                if (wantDown != _heldLmb)
                {
                    _heldLmb = wantDown;
                    _emitter.MouseButton(false, wantDown);
                }
            }
        }

        internal void ReleaseAllInputs()
        {
            _pulseReleases.Clear();
            if (_heldKeys.Count > 0)
            {
                var copy = new List<ushort>(_heldKeys);
                _heldKeys.Clear();
                foreach (ushort vk in copy)
                    _emitter.KeyUp(vk);
            }
            if (_heldLmb) { _heldLmb = false; _emitter.MouseButton(false, false); }
            if (_heldRmb) { _heldRmb = false; _emitter.MouseButton(true, false); }
            _sprintToggle = false;
            _prevBack = false;
            _backComboUsed = false;
            _prevL3 = _prevR3 = _prevRt = _prevX = false;
            _prevComboLB = _prevComboRB = _prevComboA = _prevComboB = _prevComboX = _prevComboY = false;
            _mouseRemX = _mouseRemY = 0f;
        }

        private void TriggerRumble(GamepadSnapshot s, ushort left, ushort right, int durationMs, long nowMs)
        {
            if (!_vibrationEnabled || !s.SupportsRumble || s.XInputSlot < 0 || _xSetState == null) return;
            try
            {
                var vib = new XINPUT_VIBRATION { wLeftMotorSpeed = left, wRightMotorSpeed = right };
                _xSetState((uint)s.XInputSlot, ref vib);
                _rumbleSlot = s.XInputSlot;
                _rumbleEndTickMs = nowMs + durationMs;
                _rumbleActive = true;
            }
            catch { }
        }

        private void UpdateRumble(long nowMs)
        {
            if (_rumbleActive && nowMs >= _rumbleEndTickMs)
                StopRumble();
        }

        private void StopRumble()
        {
            if (!_rumbleActive) return;
            _rumbleActive = false;
            if (_xSetState != null && _rumbleSlot >= 0)
            {
                try
                {
                    var zero = new XINPUT_VIBRATION { wLeftMotorSpeed = 0, wRightMotorSpeed = 0 };
                    _xSetState((uint)_rumbleSlot, ref zero);
                }
                catch { }
            }
        }

        // Самотестирование без физического геймпада (вызывается из верификационного скрипта)
        private sealed class MockEmitter : IInputEmitter
        {
            public readonly List<string> Events = new List<string>();
            public int TotalDx;
            public int TotalDy;
            public void KeyDown(ushort vk) { Events.Add("KD:" + vk); }
            public void KeyUp(ushort vk) { Events.Add("KU:" + vk); }
            public void MouseMove(int dx, int dy) { TotalDx += dx; TotalDy += dy; }
            public void MouseButton(bool right, bool down) { Events.Add((right ? "R" : "L") + (down ? "D" : "U")); }
        }

        public static string RunSelfTest()
        {
            int expectedSize = IntPtr.Size == 8 ? 40 : 28;
            if (Win32SendInputEmitter.StructSize != expectedSize)
                throw new InvalidOperationException("INPUT size mismatch: " + Win32SendInputEmitter.StructSize);

            var mock = new MockEmitter();
            var bridge = new GamepadBridge("", mock);
            bridge.VibrationEnabled = false;

            // Тест 1: XInput левый стик + правый стик + A/RT
            var s1 = FromXInputRaw(0x1000, 0, 220, 0, 28000, 24000, -16000, 0);
            bridge.ProcessSnapshot(s1, 100);
            if (!mock.Events.Contains("KD:" + VK_W) || !mock.Events.Contains("KD:" + VK_E) || !mock.Events.Contains("LD"))
                throw new InvalidOperationException("Basic XInput mapping failed");
            if (mock.TotalDx <= 0 || mock.TotalDy <= 0)
                throw new InvalidOperationException("Right stick mouse move failed");

            // Тест 2: Back + LB => F5 (и НЕ F1 при отпускании Back!)
            mock.Events.Clear();
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true }, 200);
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true, LB = true }, 210);
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = false, LB = false }, 220);
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true }, 350);
            if (!mock.Events.Contains("KD:" + VK_F5) || !mock.Events.Contains("KU:" + VK_F5))
                throw new InvalidOperationException("Back+LB -> F5 failed");
            if (mock.Events.Contains("KD:" + VK_F1))
                throw new InvalidOperationException("Back+LB leaked F1 on release");

            // Тест 3: Одиночное Back -> F1 при отпускании
            mock.Events.Clear();
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true }, 400);
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = false }, 420);
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true }, 550);
            if (!mock.Events.Contains("KD:" + VK_F1) || !mock.Events.Contains("KU:" + VK_F1))
                throw new InvalidOperationException("Single Back -> F1 failed");

            // Тест 4: DualSense (PS5) WinMM HID маппинг
            var psCaps = new JOYCAPSW
            {
                wMid = 0x054C, wPid = 0x0CE6,
                wXmin = 0, wXmax = 65535, wYmin = 0, wYmax = 65535,
                wZmin = 0, wZmax = 65535, wRmin = 0, wRmax = 65535,
                wUmin = 0, wUmax = 65535, wVmin = 0, wVmax = 65535,
            };
            var psInfo = new JOYINFOEX
            {
                dwXpos = 32768, dwYpos = 0, dwZpos = 32768, dwRpos = 32768,
                dwButtons = (1u << 1) | (1u << 7), // Cross (A) + R2 (RT)
                dwPOV = 0, // Up
            };
            var psSnap = FromWinMm(psInfo, psCaps, 0);
            if (!psSnap.DeviceLabel.Contains("DualSense") || !psSnap.A || psSnap.Rt < 0.9f || !psSnap.DUp || psSnap.Ly < 0.9f)
                throw new InvalidOperationException("DualSense HID mapping failed");

            // Тест 5: ReleaseAllInputs отпускает зажатые клавиши
            mock.Events.Clear();
            bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Ly = 1f, Rt = 1f }, 600);
            bridge.ReleaseAllInputs();
            if (!mock.Events.Contains("KU:" + VK_W) || !mock.Events.Contains("LU"))
                throw new InvalidOperationException("ReleaseAllInputs failed");

            return "GAMEPAD_SELF_TEST_OK(INPUT=" + Win32SendInputEmitter.StructSize + ",DualSense=OK,Combos=OK)";
        }
    }
}
