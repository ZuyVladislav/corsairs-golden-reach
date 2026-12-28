using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace GoldenReachLauncher
{
    internal sealed class GamepadDeviceInfo
    {
        public string Key;          // "XInput:0", "WinMM:1"
        public string Label;
        public string Backend;      // "XInput" | "WinMM"
    }

    internal sealed class GamepadSnapshot
    {
        public bool Connected;
        public string DeviceKey = "";
        public string DeviceLabel = "";
        public string Backend = "";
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

        public bool IsNeutral()
        {
            // Строгая радиальная проверка (< 0.20 < мёртвой зоны правого стика 0.26 и левого 0.36)
            const float r2Max = 0.20f * 0.20f;
            return (Lx * Lx + Ly * Ly) < r2Max &&
                   (Rx * Rx + Ry * Ry) < r2Max &&
                   Lt < 0.25f &&
                   Rt < 0.25f &&
                   !A && !B && !X && !Y &&
                   !LB && !RB && !Back && !Start &&
                   !L3 && !R3 &&
                   !DUp && !DDown && !DLeft && !DRight;
        }
    }

    internal interface IInputEmitter
    {
        bool KeyDown(ushort vk);
        bool KeyUp(ushort vk);
        bool MouseMove(int dx, int dy);
        bool MouseButton(bool right, bool down);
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

        // Переиспользуемый буфер (вызывается строго из одного фонового потока)
        private readonly INPUT[] _single = new INPUT[1];
        public volatile bool UseScanCodeMode = false;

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

        private bool SendKey(ushort vk, bool down)
        {
            ushort scan = (ushort)(MapVirtualKeyW(vk, 0) & 0xFF);
            uint flags = down ? 0u : KEYEVENTF_KEYUP;
            bool useScan = UseScanCodeMode && scan != 0;
            if (useScan) flags |= KEYEVENTF_SCANCODE;
            if (IsExtendedKey(vk)) flags |= KEYEVENTF_EXTENDEDKEY;

            _single[0] = new INPUT();
            _single[0].type = INPUT_KEYBOARD;
            _single[0].U.ki.wVk = useScan ? (ushort)0 : vk;
            _single[0].U.ki.wScan = scan;
            _single[0].U.ki.dwFlags = flags;
            return SendInput(1, _single, StructSize) == 1u;
        }

        public bool KeyDown(ushort vk) { return SendKey(vk, true); }
        public bool KeyUp(ushort vk) { return SendKey(vk, false); }

        public bool MouseMove(int dx, int dy)
        {
            if (dx == 0 && dy == 0) return true;
            _single[0] = new INPUT();
            _single[0].type = INPUT_MOUSE;
            _single[0].U.mi.dx = dx;
            _single[0].U.mi.dy = dy;
            _single[0].U.mi.dwFlags = MOUSEEVENTF_MOVE;
            return SendInput(1, _single, StructSize) == 1u;
        }

        public bool MouseButton(bool right, bool down)
        {
            _single[0] = new INPUT();
            _single[0].type = INPUT_MOUSE;
            _single[0].U.mi.dwFlags = right
                ? (down ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_RIGHTUP)
                : (down ? MOUSEEVENTF_LEFTDOWN : MOUSEEVENTF_LEFTUP);
            return SendInput(1, _single, StructSize) == 1u;
        }
    }

    internal sealed class GamepadBridge : IDisposable
    {
        // Win32 Virtual Keys (строго сверено с controls.ini, menu.ini и DIALOG_TERMINAL.dll)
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
        internal const ushort VK_1 = 0x31;      // Ядра
        internal const ushort VK_2 = 0x32;      // Картечь (controls.ini: control6)
        internal const ushort VK_3 = 0x33;      // Книппели (controls.ini: control7)
        internal const ushort VK_4 = 0x34;      // Бомбы
        internal const ushort VK_A = 0x41;
        internal const ushort VK_C = 0x43;      // Привязать камеру к кораблю (control40)
        internal const ushort VK_D = 0x44;
        internal const ushort VK_E = 0x45;
        internal const ushort VK_Q = 0x51;      // Режим камеры в море (control9) и 1-е лицо на суше (control41)
        internal const ushort VK_R = 0x52;      // Ускорение времени (control15)
        internal const ushort VK_S = 0x53;
        internal const ushort VK_W = 0x57;
        internal const ushort VK_F1 = 0x70;     // Журнал и Статус (control20)
        internal const ushort VK_F2 = 0x71;     // Быстрое действие на море (control14)
        internal const ushort VK_F5 = 0x74;     // Быстрое сохранение (control22, альтернативная клавиша)
        internal const ushort VK_F9 = 0x78;     // Быстрая загрузка (control23, альтернативная клавиша)
        internal const ushort VK_SCROLL = 0x91; // Переключение эффектов ReShade 6.8

        // Флаги JOYCAPS (winmm.dll)
        internal const uint JOYCAPS_HASZ = 0x0001;
        internal const uint JOYCAPS_HASR = 0x0002;
        internal const uint JOYCAPS_HASU = 0x0004;
        internal const uint JOYCAPS_HASV = 0x0008;
        internal const uint JOYCAPS_HASPOV = 0x0010;
        private const uint JOY_RETURNALL = 0x000000FF;
        private const uint JOY_RETURNPOVCTS = 0x00000040;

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

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool FreeLibrary(IntPtr hModule);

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
        private static extern int GetClassNameW(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        private readonly IInputEmitter _emitter;
        private readonly string _gameExePath;
        private IntPtr _xinputModule = IntPtr.Zero;
        private XInputGetStateDelegate _xGetState;
        private XInputSetStateDelegate _xSetState;
        private Thread _thread;
        private volatile bool _stopRequested;
        private volatile bool _enabled;
        private volatile bool _vibrationEnabled = true;
        private volatile int _sensitivityPercent = 100;
        private volatile int _targetPid;
        private volatile bool _gameFocused;
        private volatile bool _precisionMode;
        private volatile bool _boardingMode;
        private volatile string _preferredDeviceKey = "AUTO"; // "AUTO" | "XINPUT_ONLY" | "XInput:0" | "WinMM:0" ...

        private readonly object _statusLock = new object();
        private string _connectedLabel = "";
        private string _connectedKey = "";
        private bool _isConnected;
        private bool _isArmedStatus;
        private string _lastInputError = "";
        private List<GamepadDeviceInfo> _availableDevices = new List<GamepadDeviceInfo>();

        // Кэш JOYCAPSW (читается только при появлении устройства или раз в 3 секунды)
        private readonly Dictionary<uint, JOYCAPSW> _winmmCapsCache = new Dictionary<uint, JOYCAPSW>();
        private long _lastCapsRefreshMs = -10000;

        // Внутреннее состояние — принадлежит СТРОГО фоновому потоку (или тесту)
        private readonly HashSet<ushort> _heldKeys = new HashSet<ushort>();
        private readonly Dictionary<ushort, long> _pulseReleases = new Dictionary<ushort, long>();
        private readonly HashSet<string> _suppressedAfterCombo = new HashSet<string>();
        private bool _heldLmb;
        private bool _heldRmb;
        private string _activeDeviceKey = "";
        private bool _armed;
        private long _lastTickMs = -1;
        private float _mouseRemX;
        private float _mouseRemY;
        private int _consecutiveSendErrors;

        private bool _prevR3;
        private bool _prevBack;
        private bool _backComboUsed;
        private bool _prevComboLB;
        private bool _prevComboRB;
        private bool _prevComboA;
        private bool _prevComboB;
        private bool _prevComboX;
        private bool _prevComboStart;
        private bool _prevRt;
        private bool _prevA;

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
                if (pGet == IntPtr.Zero)
                {
                    FreeLibrary(h);
                    continue;
                }
                _xinputModule = h;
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

        public string PreferredDeviceKey
        {
            get { return _preferredDeviceKey; }
            set { _preferredDeviceKey = string.IsNullOrEmpty(value) ? "AUTO" : value; }
        }

        public bool IsPrecisionMode { get { return _precisionMode; } }
        public bool IsBoardingMode { get { return _boardingMode; } }
        public bool IsGameFocused { get { return _gameFocused; } }

        public void SetTargetProcessId(int pid)
        {
            _targetPid = pid;
        }

        public void GetStatusSnapshot(out bool connected, out string label, out string key, out bool armed, out string inputError, out List<GamepadDeviceInfo> devices)
        {
            lock (_statusLock)
            {
                connected = _isConnected;
                label = _connectedLabel;
                key = _connectedKey;
                armed = _isArmedStatus;
                inputError = _lastInputError;
                devices = new List<GamepadDeviceInfo>(_availableDevices);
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

        public bool Stop()
        {
            _stopRequested = true;
            bool stopped = true;
            if (_thread != null && _thread.IsAlive)
            {
                try { stopped = _thread.Join(1500); } catch { stopped = false; }
            }
            if (stopped) _thread = null;
            return stopped;
        }

        public void Dispose()
        {
            bool stopped = Stop();
            // Безопасно освобождаем XInput DLL только когда фоновый поток гарантированно завершён
            if (stopped && _xinputModule != IntPtr.Zero)
            {
                try { FreeLibrary(_xinputModule); } catch { }
                _xinputModule = IntPtr.Zero;
                _xGetState = null;
                _xSetState = null;
            }
        }

        internal static bool IsValidWinMmController(JOYCAPSW caps)
        {
            // Жёсткий анти-фантомный фильтр (P0-01):
            // системные/светодиодные HID-псевдоджойстики (например 0x0DB0:0x56D4) имеют wNumAxes=0, wNumButtons=0, wCaps=0.
            if (caps.wNumAxes < 2 || caps.wNumButtons < 8)
                return false;
            if (caps.wXmax <= caps.wXmin || caps.wYmax <= caps.wYmin)
                return false;
            return true;
        }

        private bool TryReadWinMm(uint id, bool refreshCaps, out JOYINFOEX info, out JOYCAPSW caps)
        {
            info = new JOYINFOEX();
            caps = new JOYCAPSW();

            info.dwSize = (uint)Marshal.SizeOf(typeof(JOYINFOEX));
            info.dwFlags = JOY_RETURNALL | JOY_RETURNPOVCTS;
            uint res = joyGetPosEx(id, ref info);
            if (res != 0)
            {
                info.dwFlags = JOY_RETURNALL;
                res = joyGetPosEx(id, ref info);
                if (res != 0)
                {
                    _winmmCapsCache.Remove(id);
                    return false;
                }
            }

            if (refreshCaps || !_winmmCapsCache.TryGetValue(id, out caps))
            {
                var fresh = new JOYCAPSW();
                if (joyGetDevCapsW((UIntPtr)id, ref fresh, (uint)Marshal.SizeOf(typeof(JOYCAPSW))) != 0)
                {
                    _winmmCapsCache.Remove(id);
                    return false;
                }
                _winmmCapsCache[id] = fresh;
                caps = fresh;
            }

            return IsValidWinMmController(caps);
        }

        public List<GamepadDeviceInfo> EnumerateValidDevices(bool refreshCaps = true)
        {
            var list = new List<GamepadDeviceInfo>();
            if (_xGetState != null)
            {
                for (uint i = 0; i < 4; i++)
                {
                    var st = new XINPUT_STATE();
                    if (_xGetState(i, ref st) == 0)
                    {
                        list.Add(new GamepadDeviceInfo
                        {
                            Key = "XInput:" + i,
                            Label = "Xbox / XInput #" + (i + 1),
                            Backend = "XInput",
                        });
                    }
                }
            }

            uint count = Math.Min(16u, joyGetNumDevs());
            for (uint id = 0; id < count; id++)
            {
                JOYINFOEX info;
                JOYCAPSW caps;
                if (TryReadWinMm(id, refreshCaps, out info, out caps))
                {
                    list.Add(new GamepadDeviceInfo
                    {
                        Key = "WinMM:" + id,
                        Label = BuildWinMmLabel(caps, (int)id),
                        Backend = "WinMM",
                    });
                }
            }
            return list;
        }

        public GamepadSnapshot PollHardware(long nowMs = 0)
        {
            string pref = _preferredDeviceKey ?? "AUTO";
            bool refreshCaps = (nowMs == 0) || ((nowMs - _lastCapsRefreshMs) >= 3000);
            if (refreshCaps) _lastCapsRefreshMs = nowMs;

            // Если выбран конкретный XInput слот
            if (pref.StartsWith("XInput:", StringComparison.OrdinalIgnoreCase))
            {
                uint slot;
                if (_xGetState != null && uint.TryParse(pref.Substring(7), out slot) && slot < 4)
                {
                    var st = new XINPUT_STATE();
                    if (_xGetState(slot, ref st) == 0)
                        return FromXInput(st, (int)slot);
                }
                return new GamepadSnapshot { Connected = false };
            }

            // Если выбрано конкретное WinMM устройство
            if (pref.StartsWith("WinMM:", StringComparison.OrdinalIgnoreCase))
            {
                uint id;
                if (uint.TryParse(pref.Substring(6), out id) && id < 16)
                {
                    JOYINFOEX info;
                    JOYCAPSW caps;
                    if (TryReadWinMm(id, refreshCaps, out info, out caps))
                        return FromWinMm(info, caps, (int)id);
                }
                return new GamepadSnapshot { Connected = false };
            }

            // 1. Приоритет: XInput (Xbox / Steam Deck / ROG Ally / DS4Windows)
            if (_xGetState != null)
            {
                for (uint i = 0; i < 4; i++)
                {
                    var st = new XINPUT_STATE();
                    if (_xGetState(i, ref st) == 0)
                        return FromXInput(st, (int)i);
                }
            }

            if (string.Equals(pref, "XINPUT_ONLY", StringComparison.OrdinalIgnoreCase))
                return new GamepadSnapshot { Connected = false };

            // 2. Валидные WinMM контроллеры (прошедшие IsValidWinMmController!)
            uint count = Math.Min(16u, joyGetNumDevs());
            for (uint id = 0; id < count; id++)
            {
                JOYINFOEX info;
                JOYCAPSW caps;
                if (TryReadWinMm(id, refreshCaps, out info, out caps))
                    return FromWinMm(info, caps, (int)id);
            }

            return new GamepadSnapshot { Connected = false };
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
                DeviceKey = "XInput:" + slot,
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

        // Безопасная нормализация без uint-переполнения (P2-7)
        private static float NormAxisSigned(uint val, uint minVal, uint maxVal)
        {
            if (maxVal <= minVal) return 0f;
            double t = ((double)val - (double)minVal) / ((double)maxVal - (double)minVal);
            double s = t * 2.0 - 1.0;
            if (s < -1.0) s = -1.0;
            if (s > 1.0) s = 1.0;
            return (float)s;
        }

        private static string BuildWinMmLabel(JOYCAPSW caps, int id)
        {
            if (caps.wMid == 0x054C)
            {
                if (caps.wPid == 0x0CE6 || caps.wPid == 0x0DF2)
                    return "PlayStation DualSense (WinMM)";
                if (caps.wPid == 0x05C4 || caps.wPid == 0x09CC || caps.wPid == 0x0BA0)
                    return "PlayStation DualShock 4 (WinMM)";
                return "PlayStation контроллер (WinMM)";
            }
            string nm = string.IsNullOrWhiteSpace(caps.szPname) ? ("USB-геймпад #" + (id + 1)) : caps.szPname.Trim();
            return nm + " (WinMM #" + (id + 1) + ")";
        }

        internal static GamepadSnapshot FromWinMm(JOYINFOEX info, JOYCAPSW caps, int id)
        {
            if (!IsValidWinMmController(caps))
                return new GamepadSnapshot { Connected = false };

            var snap = new GamepadSnapshot
            {
                Connected = true,
                DeviceKey = "WinMM:" + id,
                Backend = "WinMM",
                DeviceLabel = BuildWinMmLabel(caps, id),
                SupportsRumble = false,
                XInputSlot = -1,
            };

            snap.Lx = NormAxisSigned(info.dwXpos, caps.wXmin, caps.wXmax);
            snap.Ly = -NormAxisSigned(info.dwYpos, caps.wYmin, caps.wYmax);

            // Правый стик читаем ТОЛЬКО если устройство реально заявляет HASZ / HASR!
            bool hasZ = (caps.wCaps & JOYCAPS_HASZ) != 0 && caps.wZmax > caps.wZmin;
            bool hasR = (caps.wCaps & JOYCAPS_HASR) != 0 && caps.wRmax > caps.wRmin;
            snap.Rx = hasZ ? NormAxisSigned(info.dwZpos, caps.wZmin, caps.wZmax) : 0f;
            snap.Ry = hasR ? -NormAxisSigned(info.dwRpos, caps.wRmin, caps.wRmax) : 0f;

            // Крестовина POV читается ТОЛЬКО при наличии флага JOYCAPS_HASPOV!
            if ((caps.wCaps & JOYCAPS_HASPOV) != 0 && info.dwPOV < 36000)
            {
                uint pov = info.dwPOV;
                snap.DUp = (pov <= 4500 || pov >= 31500);
                snap.DRight = (pov >= 4500 && pov <= 13500);
                snap.DDown = (pov >= 13500 && pov <= 22500);
                snap.DLeft = (pov >= 22500 && pov <= 31500);
            }

            uint b = info.dwButtons;
            bool isSony = caps.wMid == 0x054C;
            if (isSony)
            {
                snap.X = (b & (1u << 0)) != 0;      // Square
                snap.A = (b & (1u << 1)) != 0;      // Cross
                snap.B = (b & (1u << 2)) != 0;      // Circle
                snap.Y = (b & (1u << 3)) != 0;      // Triangle
                snap.LB = (b & (1u << 4)) != 0;     // L1
                snap.RB = (b & (1u << 5)) != 0;     // R1
                // P1-02: строго цифровые биты L2/R2, исключая залипание при центрированных U/V=32768!
                snap.Lt = (b & (1u << 6)) != 0 ? 1f : 0f;
                snap.Rt = (b & (1u << 7)) != 0 ? 1f : 0f;
                snap.Back = (b & (1u << 8)) != 0 || (b & (1u << 13)) != 0;
                snap.Start = (b & (1u << 9)) != 0;
                snap.L3 = (b & (1u << 10)) != 0;
                snap.R3 = (b & (1u << 11)) != 0;
            }
            else
            {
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
            if (tracked > 0)
            {
                try
                {
                    using (Process tp = Process.GetProcessById(tracked))
                    {
                        if (tp.HasExited) _targetPid = 0;
                        else if (pid == (uint)tracked) return true;
                    }
                }
                catch { _targetPid = 0; }
            }

            try
            {
                using (Process p = Process.GetProcessById((int)pid))
                {
                    if (!string.Equals(p.ProcessName, "ENGINE", StringComparison.OrdinalIgnoreCase))
                        return false;
                    if (!string.IsNullOrEmpty(_gameExePath))
                    {
                        try
                        {
                            if (p.MainModule == null ||
                                !string.Equals(p.MainModule.FileName, _gameExePath, StringComparison.OrdinalIgnoreCase))
                                return false;
                        }
                        catch
                        {
                            // Не принимаем чужой/недоступный процесс без подтверждения класса окна
                            var cls = new StringBuilder(64);
                            if (GetClassNameW(hwnd, cls, cls.Capacity) <= 0 ||
                                !string.Equals(cls.ToString(), "Seadogs v 1.0", StringComparison.OrdinalIgnoreCase))
                                return false;
                        }
                    }
                    return true;
                }
            }
            catch { return false; }
        }

        private void PollLoop()
        {
            var sw = Stopwatch.StartNew();
            long lastIdleCheckMs = -1000;
            long lastDeviceEnumMs = -5000;

            try
            {
                while (!_stopRequested)
                {
                    long nowMs = sw.ElapsedMilliseconds;
                    bool activeFocus = _enabled && CheckGameForeground();
                    _gameFocused = activeFocus;

                    if ((nowMs - lastDeviceEnumMs) >= 1800)
                    {
                        lastDeviceEnumMs = nowMs;
                        var devs = EnumerateValidDevices(true);
                        lock (_statusLock) { _availableDevices = devs; }
                    }

                    if (!activeFocus && (nowMs - lastIdleCheckMs) < 350)
                    {
                        if (_heldKeys.Count > 0 || _heldLmb || _heldRmb || _armed)
                        {
                            ReleaseAllInputs();
                            StopRumble();
                            _armed = false;
                            _lastTickMs = -1;
                        }
                        Thread.Sleep(25);
                        continue;
                    }

                    lastIdleCheckMs = nowMs;
                    GamepadSnapshot snap = PollHardware(nowMs);

                    // Смена устройства -> полный сброс и ожидание нейтрали нового устройства (P1-04)
                    if (!string.Equals(snap.DeviceKey, _activeDeviceKey, StringComparison.Ordinal))
                    {
                        ReleaseAllInputs();
                        StopRumble();
                        _activeDeviceKey = snap.DeviceKey;
                        _armed = false;
                        _precisionMode = false;
                        _boardingMode = false;
                        _lastTickMs = -1;
                        _consecutiveSendErrors = 0;
                    }

                    // Повторная проверка фокуса непосредственно перед отправкой ввода (P1-06)
                    bool stillFocused = activeFocus && CheckGameForeground();
                    _gameFocused = stillFocused;

                    if (!stillFocused || !snap.Connected)
                    {
                        if (_heldKeys.Count > 0 || _heldLmb || _heldRmb || _armed)
                        {
                            ReleaseAllInputs();
                            StopRumble();
                            _armed = false;
                            _lastTickMs = -1;
                        }
                        UpdateStatusFields(snap.Connected, snap.DeviceLabel, snap.DeviceKey, false);
                        Thread.Sleep(stillFocused ? 20 : 40);
                        continue;
                    }

                    // Safety Arming Gate: не шлём ввод, пока контроллер не покажет чистую нейтраль!
                    if (!_armed)
                    {
                        if (snap.IsNeutral())
                        {
                            _armed = true;
                            _lastTickMs = nowMs;
                        }
                        UpdateStatusFields(true, snap.DeviceLabel, snap.DeviceKey, _armed);
                        Thread.Sleep(12);
                        continue;
                    }

                    ProcessSnapshot(snap, nowMs);
                    UpdateRumble(nowMs);
                    UpdateStatusFields(true, snap.DeviceLabel, snap.DeviceKey, true);
                    Thread.Sleep(8);
                }
            }
            finally
            {
                // Единственное безопасное место освобождения ввода — внутри владельца-потока (P1-07)
                ReleaseAllInputs();
                StopRumble();
                _gameFocused = false;
                _armed = false;
            }
        }

        private void UpdateStatusFields(bool connected, string label, string key, bool armed)
        {
            lock (_statusLock)
            {
                _isConnected = connected;
                _connectedLabel = connected ? (label ?? "") : "";
                _connectedKey = connected ? (key ?? "") : "";
                _isArmedStatus = armed;
                if (_consecutiveSendErrors >= 5)
                    _lastInputError = "Windows блокирует SendInput (не запускайте ENGINE.exe от администратора).";
                else if (_consecutiveSendErrors == 0)
                    _lastInputError = "";
            }
        }

        private void ClearReleasedSuppressions(GamepadSnapshot s)
        {
            if (_suppressedAfterCombo.Count == 0) return;
            if (!s.A) _suppressedAfterCombo.Remove("A");
            if (!s.B) _suppressedAfterCombo.Remove("B");
            if (!s.X) _suppressedAfterCombo.Remove("X");
            if (!s.Y) _suppressedAfterCombo.Remove("Y");
            if (!s.LB) _suppressedAfterCombo.Remove("LB");
            if (!s.RB) _suppressedAfterCombo.Remove("RB");
            if (!s.Start) _suppressedAfterCombo.Remove("Start");
            if (s.Rt <= 0.35f) _suppressedAfterCombo.Remove("RT");
            if (!s.DUp) _suppressedAfterCombo.Remove("DUp");
            if (!s.DDown) _suppressedAfterCombo.Remove("DDown");
            if (!s.DLeft) _suppressedAfterCombo.Remove("DLeft");
            if (!s.DRight) _suppressedAfterCombo.Remove("DRight");
        }

        internal void ProcessSnapshot(GamepadSnapshot s, long nowMs)
        {
            float dtSec = 0.008f;
            if (_lastTickMs >= 0 && nowMs > _lastTickMs)
                dtSec = Math.Min(0.050f, (nowMs - _lastTickMs) / 1000f);
            _lastTickMs = nowMs;

            // 1. Завершаем активные короткие импульсы (удаляем только после подтверждённого KeyUp!)
            if (_pulseReleases.Count > 0)
            {
                var toEnd = new List<ushort>();
                foreach (var kv in _pulseReleases)
                    if (nowMs >= kv.Value) toEnd.Add(kv.Key);
                foreach (ushort vk in toEnd)
                {
                    if (!_heldKeys.Contains(vk))
                    {
                        _pulseReleases.Remove(vk);
                    }
                    else if (TrackSend(_emitter.KeyUp(vk)))
                    {
                        _heldKeys.Remove(vk);
                        _pulseReleases.Remove(vk);
                    }
                }
            }

            ClearReleasedSuppressions(s);

            // Инициализируем флаг комбо ДО переключения режима Абордажа, чтобы выход из Абордажа не сбрасывал _backComboUsed!
            if (s.Back && !_prevBack)
                _backComboUsed = false;

            // 2. Переключение «Обычный режим <-> Абордаж» по Back + Start
            if (s.Back && s.Start && !_prevComboStart)
            {
                _boardingMode = !_boardingMode;
                _backComboUsed = true;
                _suppressedAfterCombo.Add("Start");
                ReleaseGameplayKeysOnly();
                TriggerRumble(s, 20000, 20000, 120, nowMs);
            }
            _prevComboStart = s.Back && s.Start;

            if (_boardingMode)
            {
                ProcessBoardingMode(s, nowMs);
                _prevBack = s.Back;
                return;
            }

            // 3. Обычный режим (Суша / Море / Диалоги / Меню)
            // Левый стик -> WASD
            const float moveThresh = 0.36f;
            SetKeyHeld(VK_W, s.Ly > moveThresh);
            SetKeyHeld(VK_S, s.Ly < -moveThresh);
            SetKeyHeld(VK_A, s.Lx < -moveThresh);
            SetKeyHeld(VK_D, s.Lx > moveThresh);

            // Правый стик -> dt-нормированный плавный курсор / камера (мёртвая зона 0.26 как в XInput, P1-11)
            if (s.R3 && !_prevR3)
            {
                _precisionMode = !_precisionMode;
                TriggerRumble(s, 9000, 14000, 45, nowMs);
            }
            _prevR3 = s.R3;

            float rx = s.Rx;
            float ry = s.Ry;
            float mag = (float)Math.Sqrt(rx * rx + ry * ry);
            const float dz = 0.26f;
            if (mag > dz)
            {
                float norm = Math.Min(1f, (mag - dz) / (1f - dz));
                float curve = 0.25f * norm + 0.75f * norm * norm;
                float pxPerSec = 1450f * (_sensitivityPercent / 100f) * (_precisionMode ? 0.42f : 1.0f);
                float dx = (rx / mag) * curve * pxPerSec * dtSec;
                float dy = -(ry / mag) * curve * pxPerSec * dtSec;
                _mouseRemX += dx;
                _mouseRemY += dy;
                int ix = (int)Math.Truncate(_mouseRemX);
                int iy = (int)Math.Truncate(_mouseRemY);
                if (ix != 0 || iy != 0)
                {
                    _mouseRemX -= ix;
                    _mouseRemY -= iy;
                    TrackSend(_emitter.MouseMove(ix, iy));
                }
            }
            else
            {
                _mouseRemX = 0f;
                _mouseRemY = 0f;
            }

            // Курки: RT -> ЛКМ (или ПКМ при зажатом Back); LT -> Shift (бег / x10 торговля / стрелки с D-Pad без ПКМ!)
            bool rt = s.Rt > 0.35f;
            bool lt = s.Lt > 0.35f;
            bool dpadAny = s.DUp || s.DDown || s.DLeft || s.DRight;

            // Крестовина: обычная = 1 Ядра, 2 Картечь, 3 Книппели, 4 Бомбы; с LT = стрелки Up/Down/Left/Right
            // Если стрелка нажата вместе с LT — подавляем обычное действие (1-4) до её физического отпускания!
            if (lt)
            {
                if (s.DUp) _suppressedAfterCombo.Add("DUp");
                if (s.DRight) _suppressedAfterCombo.Add("DRight");
                if (s.DDown) _suppressedAfterCombo.Add("DDown");
                if (s.DLeft) _suppressedAfterCombo.Add("DLeft");
            }
            SetKeyHeld(VK_1, s.DUp && !lt && !_suppressedAfterCombo.Contains("DUp"));
            SetKeyHeld(VK_2, s.DRight && !lt && !_suppressedAfterCombo.Contains("DRight"));
            SetKeyHeld(VK_3, s.DDown && !lt && !_suppressedAfterCombo.Contains("DDown"));
            SetKeyHeld(VK_4, s.DLeft && !lt && !_suppressedAfterCombo.Contains("DLeft"));

            SetKeyHeld(VK_UP, s.DUp && lt);
            SetKeyHeld(VK_RIGHT, s.DRight && lt);
            SetKeyHeld(VK_DOWN, s.DDown && lt);
            SetKeyHeld(VK_LEFT, s.DLeft && lt);

            // LT держит Shift (если сейчас не жмём стрелки с крестовины)
            SetKeyHeld(VK_SHIFT, lt && !dpadAny);

            // Умная кнопка Back (Select / Share / Touchpad) с защитой от утечки при раннем отпускании Back (P1-08)
            if (s.Back)
            {

                if (s.LB && !_prevComboLB) { PulseKey(VK_F5, 95, nowMs); _backComboUsed = true; _suppressedAfterCombo.Add("LB"); TriggerRumble(s, 22000, 22000, 110, nowMs); }
                if (s.RB && !_prevComboRB) { PulseKey(VK_F9, 95, nowMs); _backComboUsed = true; _suppressedAfterCombo.Add("RB"); }
                if (s.A && !_prevComboA) { PulseKey(VK_C, 85, nowMs); _backComboUsed = true; _suppressedAfterCombo.Add("A"); }
                if (s.X && !_prevComboX) { PulseKey(VK_Q, 85, nowMs); _backComboUsed = true; _suppressedAfterCombo.Add("X"); }
                if (s.B && !_prevComboB) { PulseKey(VK_SCROLL, 85, nowMs); _backComboUsed = true; _suppressedAfterCombo.Add("B"); }

                // P1-15: Back + Y = честное удержание Ctrl (Подзорная труба!)
                if (s.Y)
                {
                    _backComboUsed = true;
                    _suppressedAfterCombo.Add("Y");
                }
                SetKeyHeld(VK_CONTROL, s.Y);

                // Back + RT = ПКМ (камера назад / правый клик)
                if (rt)
                {
                    _backComboUsed = true;
                    _suppressedAfterCombo.Add("RT");
                }
                SetMouseHeld(false, false);
                SetMouseHeld(true, rt);

                _prevComboLB = s.LB;
                _prevComboRB = s.RB;
                _prevComboA = s.A;
                _prevComboB = s.B;
                _prevComboX = s.X;

                // Подавляем обычные действия кнопок пока зажат Back
                SetKeyHeld(VK_SPACE, false);
                SetKeyHeld(VK_RETURN, false);
                SetKeyHeld(VK_ESCAPE, false);
                SetKeyHeld(VK_F2, false);
                SetKeyHeld(VK_TAB, false);
                SetKeyHeld(VK_R, false);
                SetKeyHeld(VK_Q, false);
            }
            else
            {
                if (_prevBack && !_backComboUsed)
                    PulseKey(VK_F1, 95, nowMs);

                _prevComboLB = _prevComboRB = _prevComboA = _prevComboB = _prevComboX = false;
                SetKeyHeld(VK_CONTROL, false);
                SetMouseHeld(true, false);

                bool rtAllowed = rt && !_suppressedAfterCombo.Contains("RT");
                if (rtAllowed && !_prevRt)
                    TriggerRumble(s, 18000, 24000, 60, nowMs);
                _prevRt = rtAllowed;
                SetMouseHeld(false, rtAllowed);

                bool aAllowed = s.A && !_suppressedAfterCombo.Contains("A");
                if (aAllowed && !_prevA)
                    TriggerRumble(s, 14000, 12000, 45, nowMs);
                _prevA = aAllowed;

                SetKeyHeld(VK_SPACE, aAllowed);
                SetKeyHeld(VK_RETURN, s.X && !_suppressedAfterCombo.Contains("X"));
                SetKeyHeld(VK_ESCAPE, (s.B && !_suppressedAfterCombo.Contains("B")) || (s.Start && !_suppressedAfterCombo.Contains("Start")));
                SetKeyHeld(VK_F2, s.Y && !_suppressedAfterCombo.Contains("Y"));
                SetKeyHeld(VK_TAB, s.LB && !_suppressedAfterCombo.Contains("LB"));
                SetKeyHeld(VK_R, s.RB && !_suppressedAfterCombo.Contains("RB"));
                SetKeyHeld(VK_Q, s.L3);
            }

            _prevBack = s.Back;
        }

        private void ProcessBoardingMode(GamepadSnapshot s, long nowMs)
        {
            // Штатная таблица абордажа controls.ini (mode 2):
            // Left/Right = Левый/Правый блок; W/A/S/D = 4 направления удара; Shift = Финт
            if (s.Back)
            {
                SetKeyHeld(VK_LEFT, false);
                SetKeyHeld(VK_RIGHT, false);
                SetKeyHeld(VK_W, false);
                SetKeyHeld(VK_A, false);
                SetKeyHeld(VK_S, false);
                SetKeyHeld(VK_D, false);
                SetKeyHeld(VK_SHIFT, false);
                SetKeyHeld(VK_ESCAPE, false);
                return;
            }
            SetKeyHeld(VK_LEFT, s.LB && !_suppressedAfterCombo.Contains("LB"));
            SetKeyHeld(VK_RIGHT, s.RB && !_suppressedAfterCombo.Contains("RB"));
            SetKeyHeld(VK_W, s.Y && !_suppressedAfterCombo.Contains("Y"));
            SetKeyHeld(VK_A, s.X && !_suppressedAfterCombo.Contains("X"));
            SetKeyHeld(VK_S, s.A && !_suppressedAfterCombo.Contains("A"));
            SetKeyHeld(VK_D, s.B && !_suppressedAfterCombo.Contains("B"));
            SetKeyHeld(VK_SHIFT, s.Lt > 0.35f);
            SetKeyHeld(VK_ESCAPE, s.Start && !_suppressedAfterCombo.Contains("Start"));
        }

        private void PulseKey(ushort vk, int durationMs, long nowMs)
        {
            // P2-10: если клавиша уже зажата — коротко отпускаем для повторного нажатия
            if (_heldKeys.Contains(vk))
            {
                _heldKeys.Remove(vk);
                TrackSend(_emitter.KeyUp(vk));
            }
            if (TrackSend(_emitter.KeyDown(vk)))
            {
                _heldKeys.Add(vk);
                _pulseReleases[vk] = nowMs + durationMs;
            }
        }

        private void SetKeyHeld(ushort vk, bool wantDown)
        {
            if (!wantDown && _pulseReleases.ContainsKey(vk))
                return;
            bool isDown = _heldKeys.Contains(vk);
            if (wantDown && !isDown)
            {
                if (TrackSend(_emitter.KeyDown(vk)))
                    _heldKeys.Add(vk);
            }
            else if (!wantDown && isDown)
            {
                // Удаляем из _heldKeys только после подтверждённого KeyUp (иначе повторим на следующем тике!)
                if (TrackSend(_emitter.KeyUp(vk)))
                    _heldKeys.Remove(vk);
            }
        }

        private void SetMouseHeld(bool right, bool wantDown)
        {
            if (right)
            {
                if (wantDown != _heldRmb && TrackSend(_emitter.MouseButton(true, wantDown)))
                    _heldRmb = wantDown;
            }
            else
            {
                if (wantDown != _heldLmb && TrackSend(_emitter.MouseButton(false, wantDown)))
                    _heldLmb = wantDown;
            }
        }

        private bool TrackSend(bool ok)
        {
            if (ok) _consecutiveSendErrors = 0;
            else _consecutiveSendErrors = Math.Min(100, _consecutiveSendErrors + 1);
            return ok;
        }

        private void ReleaseGameplayKeysOnly()
        {
            // Удаляем клавиши и кнопки мыши только после подтверждённого KeyUp / MouseUp (повторяется на следующем тике при отказе!)
            var copy = new List<ushort>(_heldKeys);
            foreach (ushort vk in copy)
            {
                if (TrackSend(_emitter.KeyUp(vk)))
                {
                    _heldKeys.Remove(vk);
                    _pulseReleases.Remove(vk);
                }
            }
            if (_heldLmb && TrackSend(_emitter.MouseButton(false, false))) _heldLmb = false;
            if (_heldRmb && TrackSend(_emitter.MouseButton(true, false))) _heldRmb = false;
        }

        internal void ReleaseAllInputs()
        {
            ReleaseGameplayKeysOnly();
            _suppressedAfterCombo.Clear();
            _prevBack = false;
            _backComboUsed = false;
            _prevR3 = _prevRt = _prevA = false;
            _prevComboLB = _prevComboRB = _prevComboA = _prevComboB = _prevComboX = _prevComboStart = false;
            _mouseRemX = _mouseRemY = 0f;
        }

        private void TriggerRumble(GamepadSnapshot s, ushort left, ushort right, int durationMs, long nowMs)
        {
            if (!_vibrationEnabled || !s.SupportsRumble || s.XInputSlot < 0 || _xSetState == null) return;
            try
            {
                var vib = new XINPUT_VIBRATION { wLeftMotorSpeed = left, wRightMotorSpeed = right };
                if (_xSetState((uint)s.XInputSlot, ref vib) == 0)
                {
                    _rumbleSlot = s.XInputSlot;
                    _rumbleEndTickMs = nowMs + durationMs;
                    _rumbleActive = true;
                }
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

        // Расширенное самотестирование (включая регрессию P0-01 фантомного геймпада!)
        private sealed class MockEmitter : IInputEmitter
        {
            public readonly List<string> Events = new List<string>();
            public int TotalDx;
            public int TotalDy;
            public bool KeyDown(ushort vk) { Events.Add("KD:" + vk); return true; }
            public bool KeyUp(ushort vk) { Events.Add("KU:" + vk); return true; }
            public bool MouseMove(int dx, int dy) { TotalDx += dx; TotalDy += dy; return true; }
            public bool MouseButton(bool right, bool down) { Events.Add((right ? "R" : "L") + (down ? "D" : "U")); return true; }
        }

        public static string RunSelfTest()
        {
            int expectedSize = IntPtr.Size == 8 ? 40 : 28;
            if (Win32SendInputEmitter.StructSize != expectedSize)
                throw new InvalidOperationException("INPUT size mismatch: " + Win32SendInputEmitter.StructSize);

            // Тест 1 (P0-01): Фантомный Windows HID контроллер (wNumAxes=0, wNumButtons=0, wCaps=0) ДОЛЖЕН отклоняться!
            var phantomCaps = new JOYCAPSW
            {
                wMid = 0x0DB0, wPid = 0x56D4, szPname = "Phantom HID",
                wXmin = 0, wXmax = 65535, wYmin = 0, wYmax = 65535,
                wNumAxes = 0, wNumButtons = 0, wCaps = 0,
            };
            var phantomInfo = new JOYINFOEX { dwXpos = 0, dwYpos = 0, dwPOV = 0 };
            if (IsValidWinMmController(phantomCaps) || FromWinMm(phantomInfo, phantomCaps, 0).Connected)
                throw new InvalidOperationException("P0-01 FAILED: phantom device accepted!");

            // Тест 2 (P1-02): DualSense (PS5) с центрированными U/V=32768 в покое НЕ зажимает LT/RT!
            var psCaps = new JOYCAPSW
            {
                wMid = 0x054C, wPid = 0x0CE6,
                wXmin = 0, wXmax = 65535, wYmin = 0, wYmax = 65535,
                wZmin = 0, wZmax = 65535, wRmin = 0, wRmax = 65535,
                wUmin = 0, wUmax = 65535, wVmin = 0, wVmax = 65535,
                wNumAxes = 6, wNumButtons = 14,
                wCaps = JOYCAPS_HASZ | JOYCAPS_HASR | JOYCAPS_HASU | JOYCAPS_HASV | JOYCAPS_HASPOV,
            };
            var psIdle = new JOYINFOEX
            {
                dwXpos = 32768, dwYpos = 32768, dwZpos = 32768, dwRpos = 32768,
                dwUpos = 32768, dwVpos = 32768, dwPOV = 65535, dwButtons = 0,
            };
            var psIdleSnap = FromWinMm(psIdle, psCaps, 0);
            if (!psIdleSnap.Connected || !psIdleSnap.IsNeutral() || psIdleSnap.Lt > 0f || psIdleSnap.Rt > 0f)
                throw new InvalidOperationException("P1-02 FAILED: DualSense idle U/V=32768 triggered LT/RT!");

            var mock = new MockEmitter();
            using (var bridge = new GamepadBridge("", mock))
            {
                bridge.VibrationEnabled = false;

                // Тест 3 (P1-08): Back + X -> Q, отпускаем Back ПЕРВЫМ — X НЕ должен нажать Enter!
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true }, 100);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true, X = true }, 110);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = false, X = true }, 120);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = false, X = false }, 130);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true }, 250);
                if (!mock.Events.Contains("KD:" + VK_Q) || mock.Events.Contains("KD:" + VK_RETURN) || mock.Events.Contains("KD:" + VK_F1))
                    throw new InvalidOperationException("P1-08 FAILED: Back+X leaked Enter or F1 on early Back release!");

                // Тест 4 (P1-15): Back + Y удерживает Ctrl на всё время удержания (не 95мс импульс)
                mock.Events.Clear();
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true, Y = true }, 300);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true, Y = true }, 800);
                if (!mock.Events.Contains("KD:" + VK_CONTROL) || mock.Events.Contains("KU:" + VK_CONTROL))
                    throw new InvalidOperationException("P1-15 FAILED: Back+Y did not hold Ctrl!");
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = false, Y = false }, 820);
                if (!mock.Events.Contains("KU:" + VK_CONTROL))
                    throw new InvalidOperationException("P1-15 FAILED: Ctrl not released!");

                // Тест 5 (P1-09): LT + D-Pad = стрелки БЕЗ паразитного ПКМ
                mock.Events.Clear();
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Lt = 1f, DDown = true }, 900);
                if (!mock.Events.Contains("KD:" + VK_DOWN) || mock.Events.Contains("RD"))
                    throw new InvalidOperationException("P1-09 FAILED: LT+DDown sent RMB or missed Down!");
                bridge.ReleaseAllInputs();

                // Тест 6 (P1-13): Вход и ВЫХОД из Режима Абордажа (Back + Start) БЕЗ утечки F1!
                mock.Events.Clear();
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true, Start = true }, 1000);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true }, 1020);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, LB = true, Y = true, Lt = 1f }, 1040);
                if (!bridge.IsBoardingMode || !mock.Events.Contains("KD:" + VK_LEFT) || !mock.Events.Contains("KD:" + VK_W) || !mock.Events.Contains("KD:" + VK_SHIFT))
                    throw new InvalidOperationException("P1-13 FAILED: Boarding mode mapping broken!");
                mock.Events.Clear();
                // Выход одновременным Back + Start -> НЕ должен послать F1!
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Back = true, Start = true }, 1080);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true }, 1100);
                if (bridge.IsBoardingMode || mock.Events.Contains("KD:" + VK_F1))
                    throw new InvalidOperationException("v4.1.2 REGRESSION: Boarding exit leaked F1!");

                // Тест 6b: LT + DDown, затем отпустить LT раньше DDown -> НЕ должен послать 3 (Книппели)!
                mock.Events.Clear();
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Lt = 1f, DDown = true }, 1120);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true, Lt = 0f, DDown = true }, 1140);
                bridge.ProcessSnapshot(new GamepadSnapshot { Connected = true }, 1160);
                if (mock.Events.Contains("KD:" + VK_3))
                    throw new InvalidOperationException("v4.1.2 REGRESSION: Early LT release leaked VK_3!");

                // Тест 6c: Радиальный порог IsNeutral (0.20) строго ниже мёртвой зоны (0.26) -> даже (0.19, 0.19) не нейтраль!
                if (new GamepadSnapshot { Connected = true, Rx = 0.34f, Ry = 0.34f }.IsNeutral() ||
                    new GamepadSnapshot { Connected = true, Rx = 0.19f, Ry = 0.19f }.IsNeutral())
                    throw new InvalidOperationException("v4.1.3 REGRESSION: radial neutral threshold broken!");
                bridge.ReleaseAllInputs();

                // Тест 7: Проверка реального железа на этом ПК (фантом 0x0DB0:0x56D4 НЕ должен пройти!)
                var liveHw = bridge.PollHardware(1200);
                if (liveHw.Connected && liveHw.Backend == "WinMM" && liveHw.DeviceLabel.IndexOf("Microsoft", StringComparison.OrdinalIgnoreCase) >= 0)
                    throw new InvalidOperationException("LIVE P0-01 FAILED: phantom Microsoft joystick leaked on this PC!");
                return "GAMEPAD_V413_OK(INPUT=" + Win32SendInputEmitter.StructSize + ",AntiPhantom=OK,LiveConnected=" + liveHw.Connected + ",DualSenseIdle=OK,EarlyBackRelease=OK,CtrlHold=OK,BoardingExitNoF1=OK,EarlyLtRelease=OK,RadialNeutral=OK)";
            }
        }
    }
}
