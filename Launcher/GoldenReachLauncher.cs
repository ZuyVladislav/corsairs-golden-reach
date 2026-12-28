using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("Корсары II: Золотой Предел — Лаунчер")]
[assembly: AssemblyDescription("Официальный лаунчер ремастера «Корсары II: Золотой Предел» (v4.1.3 — 4K Ultra HD & Gamepad)")]
[assembly: AssemblyProduct("Корсары II: Золотой Предел")]
[assembly: AssemblyVersion("4.1.3.0")]
[assembly: AssemblyFileVersion("4.1.3.0")]

namespace GoldenReachLauncher
{
    internal static class Program
    {
        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        private static void EnableHighDpi()
        {
            try
            {
                if (SetProcessDpiAwarenessContext(new IntPtr(-4)))
                    return;
            }
            catch { }
            try { SetProcessDPIAware(); } catch { }
        }

        [STAThread]
        private static int Main(string[] args)
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            if (args != null && args.Any(a => string.Equals(a, "--self-test", StringComparison.OrdinalIgnoreCase)))
            {
                string gp = GamepadBridge.RunSelfTest();
                string ln = LauncherForm.RunLauncherSelfTest();
                string report = gp + " | " + ln;
                string outArg = args.FirstOrDefault(a => a.StartsWith("--out=", StringComparison.OrdinalIgnoreCase));
                if (outArg != null)
                    File.WriteAllText(outArg.Substring(6), report, Encoding.UTF8);
                return 0;
            }

            EnableHighDpi();
            CleanupPreviousSelfUpdate();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new LauncherForm());
            return 0;
        }

        private static void CleanupPreviousSelfUpdate()
        {
            try
            {
                string exe = Assembly.GetExecutingAssembly().Location;
                string oldExe = exe + ".old";
                if (File.Exists(oldExe))
                {
                    File.SetAttributes(oldExe, FileAttributes.Normal);
                    File.Delete(oldExe);
                }
            }
            catch { }
        }
    }

    internal sealed class LauncherForm : Form
    {
        private const string CurrentVersion = "v4.1.3";
        private const int BaseWidth = 780;
        private const int BaseHeight = 656;
        private const int WM_DPICHANGED = 0x02E0;
        private const long MaxPatchUncompressedBytes = 1500L * 1024L * 1024L;
        private const string ReleasesApiUrl = "https://api.github.com/repos/ZuyVladislav/corsairs-golden-reach/releases/latest";
        private const string ReleasesPageUrl = "https://github.com/ZuyVladislav/corsairs-golden-reach/releases";

        private static readonly HashSet<string> AllowedRootPatchFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "Золотой Предел.exe",
            "GoldenReach_Launcher.exe",
            "Настройки_Разрешения.bat",
            "GraphicsSettings.ps1",
            "КАК_ИГРАТЬ.txt",
            "Играть_Золотой_Предел.bat",
        };

        private static readonly Color BgDark = Color.FromArgb(11, 18, 30);
        private static readonly Color PanelDark = Color.FromArgb(18, 28, 45);
        private static readonly Color BorderGold = Color.FromArgb(196, 154, 68);
        private static readonly Color AccentGold = Color.FromArgb(242, 202, 98);
        private static readonly Color AccentGreen = Color.FromArgb(118, 218, 148);
        private static readonly Color AccentWarn = Color.FromArgb(245, 168, 92);
        private static readonly Color TextLight = Color.FromArgb(238, 234, 222);
        private static readonly Color TextMuted = Color.FromArgb(166, 178, 198);
        private static readonly Color BtnDark = Color.FromArgb(30, 44, 68);
        private static readonly Color BtnPlayBg = Color.FromArgb(198, 146, 44);
        private static readonly Color BtnPlayText = Color.FromArgb(18, 14, 8);

        private readonly string _rootDir;
        private readonly string _gameDir;
        private readonly string _isoPath;
        private readonly string _launcherIniPath;
        private readonly GamepadBridge _gamepad;
        private readonly System.Windows.Forms.Timer _gamepadUiTimer;
        private readonly ToolTip _toolTip;
        private float _dpi;
        private bool _rebuildingUi;

        private ComboBox _cmbUiScale;
        private ComboBox _cmbRender3D;
        private RadioButton _rbFullscreen;
        private RadioButton _rbWindowed;
        private CheckBox _chkReshade;
        private CheckBox _chkGamepad;
        private CheckBox _chkVibration;
        private ComboBox _cmbGamepadDevice;
        private ComboBox _cmbSensitivity;
        private Label _lblGamepadStatus;
        private Label _lblStatus;
        private Label _lblRenderHint;
        private Button _btnPlay;
        private Button _btnApply;
        private Button _btnSaves;
        private Button _btnPatch;
        private Button _btnUpdate;
        private Button _btnHelp;
        private Button _btnGamepadMap;
        private Image _bannerImage;
        private bool _settingsDirty;
        private bool _loadingUi;

        // Текущий список опций устройств в выпадашке геймпада (Key -> Label)
        private readonly List<Tuple<string, string>> _deviceOptions = new List<Tuple<string, string>>();
        private string _selectedDeviceKey = "AUTO";
        private string _custom3DRes;
        private string _custom3DAa;
        private string _custom3DVram;

        private readonly Tuple<string, int, int>[] _uiScales = new[]
        {
            Tuple.Create("1600 x 900  (16:9 HD+ — Монитор, рекомендуется)", 1600, 900),
            Tuple.Create("1280 x 720  (16:9 — Крупный UI для 4K-ТВ / ноутбука)", 1280, 720),
        };

        // Независимые 3D-пресеты [DirectX]: (Метка, Resolution, Antialiasing, VRAM)
        // Для "AUTO" Antialiasing подбирается по текущему экрану (4x на 4K / 8x до 2K).
        private readonly Tuple<string, string, string, string>[] _render3DPresets = new[]
        {
            Tuple.Create("Авто (по экрану: 4x на 4K / 8x до 2K)", "max", "AUTO", "1024"),
            Tuple.Create("Full HD 1080p  (1920 x 1080)  •  8x MSAA", "1920x1080", "8x", "1024"),
            Tuple.Create("2K QHD 1440p  (2560 x 1440)  •  8x MSAA", "2560x1440", "8x", "1024"),
            Tuple.Create("4K Ultra HD 2160p  (3840 x 2160)  •  4x MSAA", "3840x2160", "4x", "2048"),
            Tuple.Create("4K Лёгкий 2160p  (3840 x 2160)  •  2x MSAA", "3840x2160", "2x", "1024"),
            Tuple.Create("4K Макс. FPS 2160p  (3840 x 2160)  •  без MSAA", "3840x2160", "off", "1024"),
        };

        private readonly Tuple<string, int>[] _sensitivities = new[]
        {
            Tuple.Create("60%  (плавный)", 60),
            Tuple.Create("80%  (мягкий)", 80),
            Tuple.Create("100% (стандарт)", 100),
            Tuple.Create("130% (быстрый)", 130),
            Tuple.Create("160% (резкий)", 160),
        };

        public LauncherForm()
        {
            _rootDir = (Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? AppDomain.CurrentDomain.BaseDirectory).TrimEnd('\\');
            _gameDir = ResolveGameDir(_rootDir);
            _isoPath = ResolveIsoPath(_rootDir);
            _launcherIniPath = Path.Combine(_rootDir, "GoldenReach_Launcher.ini");
            _toolTip = new ToolTip { AutoPopDelay = 8000, InitialDelay = 300 };

            _dpi = ComputeSafeDpiScale(96f);
            using (Graphics g = CreateGraphics())
                _dpi = ComputeSafeDpiScale(g.DpiX);

            Text = "Корсары II: Золотой Предел — Лаунчер " + CurrentVersion;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.None;
            ClientSize = new Size(S(BaseWidth), S(BaseHeight));
            BackColor = BgDark;
            ForeColor = TextLight;
            Font = MakeFont("Segoe UI", 9.1f, FontStyle.Regular);
            DoubleBuffered = true;

            try
            {
                var asm = Assembly.GetExecutingAssembly();
                string icoRes = asm.GetManifestResourceNames()
                    .FirstOrDefault(n => n.EndsWith("golden_reach.ico", StringComparison.OrdinalIgnoreCase));
                if (icoRes != null)
                {
                    using (Stream st = asm.GetManifestResourceStream(icoRes))
                        if (st != null) Icon = new Icon(st);
                }
                else
                {
                    Icon = Icon.ExtractAssociatedIcon(asm.Location);
                }
            }
            catch { }

            _bannerImage = LoadEmbeddedBanner();
            BuildUi();
            LoadCurrentSettings();

            _gamepad = new GamepadBridge(Path.Combine(_gameDir, "ENGINE.exe"));
            ApplyGamepadBridgeOptions();
            _gamepad.Start();

            _gamepadUiTimer = new System.Windows.Forms.Timer { Interval = 550 };
            _gamepadUiTimer.Tick += OnGamepadUiTick;
            _gamepadUiTimer.Start();
            UpdateGamepadStatusLabel();
        }

        private float ComputeSafeDpiScale(float rawDpi)
        {
            float scale = Math.Max(1.0f, Math.Min(2.25f, rawDpi / 96f));
            try
            {
                Rectangle wa = Screen.FromControl(this).WorkingArea;
                // Гарантируем, что форма полностью помещается на экран (1366x768@125%, 1080p@200%, P1-25)
                float maxW = (wa.Width - 36f) / (float)BaseWidth;
                float maxH = (wa.Height - 56f) / (float)BaseHeight;
                float cap = Math.Min(maxW, maxH);
                if (cap > 0.75f && scale > cap)
                    scale = cap;
            }
            catch { }
            return Math.Max(0.80f, scale);
        }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == WM_DPICHANGED && !_rebuildingUi)
            {
                int newDpiX = m.WParam.ToInt32() & 0xFFFF;
                float nextScale = ComputeSafeDpiScale(newDpiX);
                if (Math.Abs(nextScale - _dpi) >= 0.05f)
                    RebuildForDpi(nextScale);
            }
        }

        private void RebuildForDpi(float nextScale)
        {
            _rebuildingUi = true;
            try
            {
                int uiIdx = _cmbUiScale != null ? _cmbUiScale.SelectedIndex : 0;
                int r3dIdx = _cmbRender3D != null ? _cmbRender3D.SelectedIndex : 0;
                bool fs = _rbFullscreen == null || _rbFullscreen.Checked;
                bool rs = _chkReshade == null || _chkReshade.Checked;
                bool gp = _chkGamepad != null && _chkGamepad.Checked;
                bool vib = _chkVibration == null || _chkVibration.Checked;
                int sensIdx = _cmbSensitivity != null ? _cmbSensitivity.SelectedIndex : 2;
                bool dirty = _settingsDirty;

                _dpi = nextScale;
                SuspendLayout();
                Controls.Clear();
                ClientSize = new Size(S(BaseWidth), S(BaseHeight));
                Font = MakeFont("Segoe UI", 9.1f, FontStyle.Regular);
                BuildUi();
                _loadingUi = true;
                try
                {
                    LoadCurrentSettings();
                    if (uiIdx >= 0 && uiIdx < _cmbUiScale.Items.Count) _cmbUiScale.SelectedIndex = uiIdx;
                    if (r3dIdx >= 0 && r3dIdx < _cmbRender3D.Items.Count) _cmbRender3D.SelectedIndex = r3dIdx;
                    _rbFullscreen.Checked = fs;
                    _rbWindowed.Checked = !fs;
                    if (_chkReshade.Enabled) _chkReshade.Checked = rs;
                    _chkGamepad.Checked = gp;
                    _chkVibration.Checked = vib;
                    if (sensIdx >= 0 && sensIdx < _cmbSensitivity.Items.Count) _cmbSensitivity.SelectedIndex = sensIdx;
                    _settingsDirty = dirty;
                }
                finally { _loadingUi = false; }
                ResumeLayout(true);
                UpdateRenderHint();
                UpdateGamepadStatusLabel();
            }
            finally { _rebuildingUi = false; }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (_gamepadUiTimer != null)
            {
                _gamepadUiTimer.Stop();
                _gamepadUiTimer.Dispose();
            }
            if (_gamepad != null)
                _gamepad.Dispose();
            if (_toolTip != null)
                _toolTip.Dispose();
            base.OnFormClosing(e);
        }

        private int S(int px)
        {
            return (int)Math.Round(px * _dpi);
        }

        private Font MakeFont(string family, float pt, FontStyle style)
        {
            return new Font(family, pt * (96f / 72f) * _dpi, style, GraphicsUnit.Pixel);
        }

        private static string ResolveGameDir(string root)
        {
            string sub = Path.Combine(root, "Game");
            if (File.Exists(Path.Combine(sub, "ENGINE.exe"))) return sub;
            if (File.Exists(Path.Combine(root, "ENGINE.exe"))) return root;
            return sub;
        }

        private static string ResolveIsoPath(string root)
        {
            string[] candidates = new[]
            {
                Path.Combine(root, "DiscImage", "Sea.Dogs.RUS.data.iso"),
                Path.Combine(root, "..", "Original", "DiscImage", "Sea.Dogs.RUS.data.iso"),
                Path.Combine(root, "Original", "DiscImage", "Sea.Dogs.RUS.data.iso"),
            };
            foreach (string c in candidates)
            {
                try
                {
                    string full = Path.GetFullPath(c);
                    if (File.Exists(full)) return full;
                }
                catch { }
            }
            return null;
        }

        private static Image LoadEmbeddedBanner()
        {
            try
            {
                var asm = Assembly.GetExecutingAssembly();
                string resName = asm.GetManifestResourceNames()
                    .FirstOrDefault(n => n.EndsWith("launcher_banner.jpg", StringComparison.OrdinalIgnoreCase));
                if (resName != null)
                {
                    using (Stream st = asm.GetManifestResourceStream(resName))
                        if (st != null) return Image.FromStream(st);
                }
            }
            catch { }
            return null;
        }

        private void BuildUi()
        {
            var header = new Panel
            {
                Location = new Point(0, 0),
                Size = new Size(S(BaseWidth), S(200)),
                BackColor = Color.FromArgb(14, 24, 40),
            };
            header.Paint += (s, e) =>
            {
                Graphics g = e.Graphics;
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
                if (_bannerImage != null)
                    g.DrawImage(_bannerImage, new Rectangle(0, 0, header.Width, header.Height));
                else
                    using (var br = new LinearGradientBrush(header.ClientRectangle, Color.FromArgb(18, 44, 72), BgDark, 90f))
                        g.FillRectangle(br, header.ClientRectangle);

                using (var pen = new Pen(BorderGold, Math.Max(1f, S(2))))
                    g.DrawLine(pen, 0, header.Height - 1, header.Width, header.Height - 1);

                using (var fTitle = MakeFont("Georgia", 23.0f, FontStyle.Bold))
                using (var fSub = MakeFont("Segoe UI", 9.8f, FontStyle.Regular))
                using (var bShadow = new SolidBrush(Color.FromArgb(205, 0, 0, 0)))
                using (var bGold = new SolidBrush(AccentGold))
                using (var bSub = new SolidBrush(TextLight))
                {
                    string sub = "Definitive Edition " + CurrentVersion + "  •  4K Ultra HD 3D  •  Геймпад  •  100% русская озвучка";
                    g.DrawString("КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ", fTitle, bShadow, S(26), S(118));
                    g.DrawString("КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ", fTitle, bGold, S(24), S(116));
                    g.DrawString(sub, fSub, bShadow, S(27), S(163));
                    g.DrawString(sub, fSub, bSub, S(26), S(162));
                }
            };
            Controls.Add(header);

            // Левая карточка: Графика, 4K и ReShade
            var leftCard = CreateCard(new Point(S(22), S(214)), new Size(S(392), S(258)), "ГРАФИКА, 4K ULTRA HD И RESHADE");
            Controls.Add(leftCard);

            var lblUi = new Label
            {
                Text = "Масштаб интерфейса (16:9):",
                Location = new Point(S(16), S(35)),
                Size = new Size(S(360), S(18)),
                ForeColor = TextMuted,
            };
            leftCard.Controls.Add(lblUi);

            _cmbUiScale = CreateDarkCombo(new Point(S(16), S(55)), new Size(S(360), S(26)));
            foreach (var r in _uiScales) _cmbUiScale.Items.Add(r.Item1);
            _cmbUiScale.SelectedIndex = 0;
            _cmbUiScale.SelectedIndexChanged += OnGraphicsOptionChanged;
            leftCard.Controls.Add(_cmbUiScale);

            var lbl3d = new Label
            {
                Text = "Внутренний 3D-рендер (dgVoodoo2 [DirectX]):",
                Location = new Point(S(16), S(87)),
                Size = new Size(S(360), S(18)),
                ForeColor = TextMuted,
            };
            leftCard.Controls.Add(lbl3d);

            _cmbRender3D = CreateDarkCombo(new Point(S(16), S(107)), new Size(S(360), S(26)));
            foreach (var r in _render3DPresets) _cmbRender3D.Items.Add(r.Item1);
            _cmbRender3D.SelectedIndex = 0;
            _cmbRender3D.SelectedIndexChanged += OnGraphicsOptionChanged;
            leftCard.Controls.Add(_cmbRender3D);

            _rbFullscreen = new RadioButton
            {
                Text = "Полноэкранный (без рамок)",
                Location = new Point(S(16), S(142)),
                Size = new Size(S(216), S(22)),
                ForeColor = TextLight,
                Checked = true,
            };
            _rbWindowed = new RadioButton
            {
                Text = "Оконный режим",
                Location = new Point(S(236), S(142)),
                Size = new Size(S(142), S(22)),
                ForeColor = TextLight,
            };
            _rbFullscreen.CheckedChanged += OnGraphicsOptionChanged;
            _rbWindowed.CheckedChanged += OnGraphicsOptionChanged;
            leftCard.Controls.Add(_rbFullscreen);
            leftCard.Controls.Add(_rbWindowed);

            _chkReshade = new CheckBox
            {
                Text = "ReShade 6.8 (Bloom, CAS-резкость, цветокоррекция)",
                Location = new Point(S(16), S(170)),
                Size = new Size(S(362), S(22)),
                ForeColor = AccentGold,
                Checked = true,
            };
            _chkReshade.CheckedChanged += OnGraphicsOptionChanged;
            leftCard.Controls.Add(_chkReshade);

            _lblRenderHint = new Label
            {
                Text = "",
                Location = new Point(S(16), S(193)),
                Size = new Size(S(360), S(18)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.1f, FontStyle.Regular),
            };
            leftCard.Controls.Add(_lblRenderHint);

            _btnApply = CreateActionButton("Сохранить настройки", new Point(S(16), S(216)), new Size(S(360), S(30)), false);
            _btnApply.Click += OnApplySettings;
            leftCard.Controls.Add(_btnApply);

            // Правая карточка: Запуск и обслуживание
            var rightCard = CreateCard(new Point(S(428), S(214)), new Size(S(330), S(258)), "ЗАПУСК И ОБСЛУЖИВАНИЕ");
            Controls.Add(rightCard);

            _btnPlay = CreateActionButton("▶   ИГРАТЬ В ЗОЛОТОЙ ПРЕДЕЛ", new Point(S(16), S(38)), new Size(S(298), S(54)), true);
            _btnPlay.Font = MakeFont("Segoe UI", 11.1f, FontStyle.Bold);
            _btnPlay.Click += OnPlayClicked;
            rightCard.Controls.Add(_btnPlay);

            _btnSaves = CreateActionButton("Папка сохранений (SAVES)", new Point(S(16), S(104)), new Size(S(298), S(34)), false);
            _btnSaves.Click += OnOpenSaves;
            rightCard.Controls.Add(_btnSaves);

            _btnPatch = CreateActionButton("Применить патч (.zip)", new Point(S(16), S(146)), new Size(S(144), S(34)), false);
            _btnPatch.Click += OnApplyPatch;
            rightCard.Controls.Add(_btnPatch);

            _btnUpdate = CreateActionButton("Обновления", new Point(S(170), S(146)), new Size(S(144), S(34)), false);
            _btnUpdate.Click += OnCheckUpdates;
            rightCard.Controls.Add(_btnUpdate);

            _btnHelp = CreateActionButton("Управление (WASD) и подсказки", new Point(S(16), S(190)), new Size(S(298), S(34)), false);
            _btnHelp.Click += OnShowHelp;
            rightCard.Controls.Add(_btnHelp);

            var lblTip = new Label
            {
                Text = "Не закрывайте лаунчер, если играете с геймпада.",
                Location = new Point(S(16), S(231)),
                Size = new Size(S(298), S(17)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.1f, FontStyle.Regular),
                TextAlign = ContentAlignment.MiddleCenter,
            };
            rightCard.Controls.Add(lblTip);

            // Нижняя карточка: Встроенный геймпад с выбором контроллера
            var gpCard = CreateCard(new Point(S(22), S(484)), new Size(S(736), S(130)), "ГЕЙМПАД (XBOX / XINPUT • PLAYSTATION / USB WINMM)");
            Controls.Add(gpCard);

            // Безопасный дефолт (P0-01): выключен, пока пользователь явно не включит
            _chkGamepad = new CheckBox
            {
                Text = "Включить управление с геймпада во время игры",
                Location = new Point(S(16), S(36)),
                Size = new Size(S(318), S(22)),
                ForeColor = TextLight,
                Checked = false,
            };
            _chkGamepad.CheckedChanged += OnGamepadOptionChanged;
            gpCard.Controls.Add(_chkGamepad);

            _chkVibration = new CheckBox
            {
                Text = "Вибрация (XInput)",
                Location = new Point(S(342), S(36)),
                Size = new Size(S(138), S(22)),
                ForeColor = TextLight,
                Checked = true,
            };
            _chkVibration.CheckedChanged += OnGamepadOptionChanged;
            gpCard.Controls.Add(_chkVibration);

            var lblSens = new Label
            {
                Text = "Стик:",
                Location = new Point(S(486), S(38)),
                Size = new Size(S(42), S(18)),
                ForeColor = TextMuted,
            };
            gpCard.Controls.Add(lblSens);

            _cmbSensitivity = CreateDarkCombo(new Point(S(528), S(34)), new Size(S(192), S(24)));
            foreach (var sv in _sensitivities) _cmbSensitivity.Items.Add(sv.Item1);
            _cmbSensitivity.SelectedIndex = 2;
            _cmbSensitivity.SelectedIndexChanged += OnGamepadOptionChanged;
            gpCard.Controls.Add(_cmbSensitivity);

            var lblDev = new Label
            {
                Text = "Контроллер:",
                Location = new Point(S(16), S(68)),
                Size = new Size(S(84), S(18)),
                ForeColor = TextMuted,
            };
            gpCard.Controls.Add(lblDev);

            _cmbGamepadDevice = CreateDarkCombo(new Point(S(102), S(64)), new Size(S(410), S(24)));
            RefreshDeviceCombo(new List<GamepadDeviceInfo>());
            _cmbGamepadDevice.SelectedIndexChanged += OnGamepadOptionChanged;
            gpCard.Controls.Add(_cmbGamepadDevice);

            _btnGamepadMap = CreateActionButton("Схема кнопок геймпада", new Point(S(528), S(63)), new Size(S(192), S(27)), false);
            _btnGamepadMap.Font = MakeFont("Segoe UI", 8.6f, FontStyle.Regular);
            _btnGamepadMap.Click += OnShowGamepadMap;
            gpCard.Controls.Add(_btnGamepadMap);

            _lblGamepadStatus = new Label
            {
                Text = "○ Геймпад отключён (отметьте галочку выше при подключённом контроллере).",
                Location = new Point(S(16), S(97)),
                Size = new Size(S(704), S(22)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.6f, FontStyle.Regular),
                TextAlign = ContentAlignment.MiddleLeft,
                AutoEllipsis = true,
            };
            gpCard.Controls.Add(_lblGamepadStatus);

            _lblStatus = new Label
            {
                Location = new Point(S(22), S(620)),
                Size = new Size(S(736), S(28)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.7f, FontStyle.Regular),
                TextAlign = ContentAlignment.MiddleLeft,
                AutoEllipsis = true,
            };
            Controls.Add(_lblStatus);
        }

        private ComboBox CreateDarkCombo(Point loc, Size size)
        {
            return new ComboBox
            {
                Location = loc,
                Size = size,
                DropDownStyle = ComboBoxStyle.DropDownList,
                BackColor = BtnDark,
                ForeColor = TextLight,
                FlatStyle = FlatStyle.Flat,
            };
        }

        private void OnGraphicsOptionChanged(object sender, EventArgs e)
        {
            if (_loadingUi) return;
            _settingsDirty = true;
            UpdateRenderHint();
        }

        private void UpdateRenderHint()
        {
            if (_lblRenderHint == null || _cmbRender3D == null) return;
            Rectangle scr = Screen.FromControl(this).Bounds;
            int idx = Math.Max(0, _cmbRender3D.SelectedIndex);
            bool is4k = idx >= 3 && idx < _render3DPresets.Length;
            if (is4k && (scr.Width < 3840 || scr.Height < 2160))
            {
                _lblRenderHint.ForeColor = AccentWarn;
                _lblRenderHint.Text = string.Format("Экран {0}x{1}: 4K будет работать как SSAA-сглаживание с доп. нагрузкой.", scr.Width, scr.Height);
            }
            else if (is4k)
            {
                _lblRenderHint.ForeColor = AccentGreen;
                _lblRenderHint.Text = string.Format("4K-экран {0}x{1}: нативный 4K 3D (для дивана выберите UI 1280x720).", scr.Width, scr.Height);
            }
            else
            {
                _lblRenderHint.ForeColor = TextMuted;
                _lblRenderHint.Text = string.Format("Экран: {0}x{1} • Лимит 60 FPS • ReShade: ScrollLock", scr.Width, scr.Height);
            }
        }

        private void RefreshDeviceCombo(List<GamepadDeviceInfo> detected)
        {
            var next = new List<Tuple<string, string>>
            {
                Tuple.Create("AUTO", "Авто (приоритет Xbox / XInput, затем валидный WinMM)"),
                Tuple.Create("XINPUT_ONLY", "Только Xbox / XInput (игнорировать WinMM)"),
            };
            foreach (var d in detected)
                next.Add(Tuple.Create(d.Key, d.Label));

            bool same = next.Count == _deviceOptions.Count;
            if (same)
            {
                for (int i = 0; i < next.Count; i++)
                {
                    if (!string.Equals(next[i].Item1, _deviceOptions[i].Item1, StringComparison.Ordinal) ||
                        !string.Equals(next[i].Item2, _deviceOptions[i].Item2, StringComparison.Ordinal))
                    {
                        same = false;
                        break;
                    }
                }
            }
            if (same && _cmbGamepadDevice.Items.Count == next.Count) return;

            bool prevLoading = _loadingUi;
            _loadingUi = true;
            try
            {
                _deviceOptions.Clear();
                _deviceOptions.AddRange(next);
                _cmbGamepadDevice.Items.Clear();
                foreach (var opt in _deviceOptions)
                    _cmbGamepadDevice.Items.Add(opt.Item2);
                int sel = _deviceOptions.FindIndex(o => string.Equals(o.Item1, _selectedDeviceKey, StringComparison.OrdinalIgnoreCase));
                _cmbGamepadDevice.SelectedIndex = sel >= 0 ? sel : 0;
            }
            finally { _loadingUi = prevLoading; }
        }

        private Panel CreateCard(Point loc, Size size, string title)
        {
            var p = new Panel { Location = loc, Size = size, BackColor = PanelDark };
            p.Paint += (s, e) =>
            {
                e.Graphics.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
                using (var pen = new Pen(Color.FromArgb(95, BorderGold), 1f))
                    e.Graphics.DrawRectangle(pen, 0, 0, p.Width - 1, p.Height - 1);
                using (var f = MakeFont("Segoe UI", 8.2f, FontStyle.Bold))
                using (var br = new SolidBrush(AccentGold))
                    e.Graphics.DrawString(title, f, br, S(15), S(9));
                using (var pen2 = new Pen(Color.FromArgb(60, BorderGold), 1f))
                    e.Graphics.DrawLine(pen2, S(14), S(28), p.Width - S(14), S(28));
            };
            return p;
        }

        private Button CreateActionButton(string text, Point loc, Size size, bool primary)
        {
            var b = new Button
            {
                Text = text,
                Location = loc,
                Size = size,
                FlatStyle = FlatStyle.Flat,
                BackColor = primary ? BtnPlayBg : BtnDark,
                ForeColor = primary ? BtnPlayText : TextLight,
                Cursor = Cursors.Hand,
            };
            b.FlatAppearance.BorderColor = primary ? AccentGold : Color.FromArgb(110, BorderGold);
            b.FlatAppearance.BorderSize = 1;
            b.FlatAppearance.MouseOverBackColor = primary ? AccentGold : Color.FromArgb(44, 64, 96);
            return b;
        }

        private void SetStatus(string msg, bool isError = false)
        {
            _lblStatus.ForeColor = isError ? Color.FromArgb(245, 128, 120) : TextMuted;
            _lblStatus.Text = msg;
            _toolTip.SetToolTip(_lblStatus, msg);
        }

        private void OnGamepadOptionChanged(object sender, EventArgs e)
        {
            if (_loadingUi) return;
            if (_cmbGamepadDevice != null && _cmbGamepadDevice.SelectedIndex >= 0 && _cmbGamepadDevice.SelectedIndex < _deviceOptions.Count)
                _selectedDeviceKey = _deviceOptions[_cmbGamepadDevice.SelectedIndex].Item1;
            ApplyGamepadBridgeOptions();
            string saveErr;
            if (!TrySaveLauncherIni(out saveErr))
                SetStatus("Не удалось сохранить настройки геймпада: " + saveErr, true);
            UpdateGamepadStatusLabel();
        }

        private void ApplyGamepadBridgeOptions()
        {
            if (_gamepad == null) return;
            _gamepad.Enabled = _chkGamepad.Checked;
            _gamepad.VibrationEnabled = _chkVibration.Checked;
            _gamepad.PreferredDeviceKey = _selectedDeviceKey;
            int sensIdx = Math.Max(0, Math.Min(_sensitivities.Length - 1, _cmbSensitivity.SelectedIndex));
            _gamepad.SensitivityPercent = _sensitivities[sensIdx].Item2;
        }

        private void OnGamepadUiTick(object sender, EventArgs e)
        {
            UpdateGamepadStatusLabel();
        }

        private void UpdateGamepadStatusLabel()
        {
            if (_gamepad == null || _lblGamepadStatus == null) return;
            bool conn, armed;
            string label, key, err;
            List<GamepadDeviceInfo> devs;
            _gamepad.GetStatusSnapshot(out conn, out label, out key, out armed, out err, out devs);
            RefreshDeviceCombo(devs);

            string text;
            if (!_chkGamepad.Checked)
            {
                _lblGamepadStatus.ForeColor = TextMuted;
                text = devs.Count > 0
                    ? ("○ Геймпад отключён (обнаружено контроллеров: " + devs.Count + " — отметьте галочку выше).")
                    : "○ Геймпад отключён (подключите Xbox / DualSense / USB-контроллер и включите галочку).";
            }
            else if (!string.IsNullOrEmpty(err))
            {
                _lblGamepadStatus.ForeColor = Color.FromArgb(245, 128, 120);
                text = "⚠ " + err;
            }
            else if (conn)
            {
                _lblGamepadStatus.ForeColor = AccentGreen;
                string mode = "";
                if (_gamepad.IsGameFocused)
                {
                    if (!armed) mode = "  •  Отпустите стики/кнопки для активации";
                    else if (_gamepad.IsBoardingMode) mode = "  •  Активен [РЕЖИМ АБОРДАЖА]";
                    else if (_gamepad.IsPrecisionMode) mode = "  •  Активен (точный курсор)";
                    else mode = "  •  Активен в игре";
                }
                else
                {
                    mode = "  •  Готов (активируется при фокусе игры)";
                }
                text = "● Подключён: " + label + mode;
            }
            else
            {
                _lblGamepadStatus.ForeColor = TextMuted;
                text = "○ Валидный геймпад не обнаружен — подключите Xbox / XInput или USB-контроллер.";
            }
            _lblGamepadStatus.Text = text;
            _toolTip.SetToolTip(_lblGamepadStatus, text);
        }

        private void LoadLauncherIni()
        {
            if (!File.Exists(_launcherIniPath)) return;
            try
            {
                string txt = File.ReadAllText(_launcherIniPath, Encoding.UTF8);
                var mEn = Regex.Match(txt, @"(?mi)^GamepadEnabled\s*=\s*(\S+)");
                if (mEn.Success)
                    _chkGamepad.Checked = string.Equals(mEn.Groups[1].Value, "1") || string.Equals(mEn.Groups[1].Value, "true", StringComparison.OrdinalIgnoreCase);

                var mVib = Regex.Match(txt, @"(?mi)^GamepadVibration\s*=\s*(\S+)");
                if (mVib.Success)
                    _chkVibration.Checked = !string.Equals(mVib.Groups[1].Value, "0") && !string.Equals(mVib.Groups[1].Value, "false", StringComparison.OrdinalIgnoreCase);

                var mSens = Regex.Match(txt, @"(?mi)^GamepadSensitivity\s*=\s*(\d+)");
                int sv;
                if (mSens.Success && int.TryParse(mSens.Groups[1].Value, out sv))
                {
                    int idx = Array.FindIndex(_sensitivities, x => x.Item2 == sv);
                    if (idx >= 0) _cmbSensitivity.SelectedIndex = idx;
                }

                var mDev = Regex.Match(txt, @"(?mi)^GamepadDevice\s*=\s*(\S+)");
                if (mDev.Success)
                    _selectedDeviceKey = mDev.Groups[1].Value.Trim();
            }
            catch (Exception ex)
            {
                SetStatus("Не удалось прочитать GoldenReach_Launcher.ini: " + ex.Message, true);
            }
        }

        internal static bool WriteAtomicUtf8(string path, string content, out string error)
        {
            error = null;
            string tmp = path + ".tmp-" + Guid.NewGuid().ToString("N");
            try
            {
                byte[] data = new UTF8Encoding(false).GetBytes(content);
                File.WriteAllBytes(tmp, data);
                if (File.Exists(path))
                    File.Replace(tmp, path, null);
                else
                    File.Move(tmp, path);
                return true;
            }
            catch (Exception ex)
            {
                error = ex.Message;
                return false;
            }
            finally
            {
                try { if (File.Exists(tmp)) File.Delete(tmp); } catch { }
            }
        }

        private bool TrySaveLauncherIni(out string error)
        {
            int sensIdx = Math.Max(0, Math.Min(_sensitivities.Length - 1, _cmbSensitivity.SelectedIndex));
            string content =
                "[Launcher]\r\n" +
                "GamepadEnabled=" + (_chkGamepad.Checked ? "1" : "0") + "\r\n" +
                "GamepadVibration=" + (_chkVibration.Checked ? "1" : "0") + "\r\n" +
                "GamepadSensitivity=" + _sensitivities[sensIdx].Item2 + "\r\n" +
                "GamepadDevice=" + (_selectedDeviceKey ?? "AUTO") + "\r\n";
            return WriteAtomicUtf8(_launcherIniPath, content, out error);
        }

        private bool IsGameRunning()
        {
            string engineExe = Path.Combine(_gameDir, "ENGINE.exe");
            Process[] list = Process.GetProcessesByName("ENGINE");
            try
            {
                foreach (Process p in list)
                {
                    try
                    {
                        if (p.MainModule != null &&
                            string.Equals(p.MainModule.FileName, engineExe, StringComparison.OrdinalIgnoreCase))
                            return true;
                    }
                    catch { return true; }
                }
                return false;
            }
            finally
            {
                foreach (Process p in list)
                    try { p.Dispose(); } catch { }
            }
        }

        private void LoadCurrentSettings()
        {
            _loadingUi = true;
            try
            {
                LoadLauncherIni();

                string engineExe = Path.Combine(_gameDir, "ENGINE.exe");
                if (!File.Exists(engineExe))
                {
                    _btnPlay.Enabled = false;
                    _btnApply.Enabled = false;
                    SetStatus("Не найден файл Game\\ENGINE.exe. Распакуйте архив целиком в отдельную папку.", true);
                    return;
                }

                string iniPath = Path.Combine(_gameDir, "engine.ini");
                if (File.Exists(iniPath))
                {
                    string ini = ReadLatin1(iniPath);
                    int w = ReadIntIni(ini, "WINDOW_WIDTH", 1600);
                    int h = ReadIntIni(ini, "WINDOW_HEIGHT", 900);
                    int idx = Array.FindIndex(_uiScales, r => r.Item2 == w && r.Item3 == h);
                    _cmbUiScale.SelectedIndex = idx >= 0 ? idx : 0;
                }

                string dgPath = Path.Combine(_gameDir, "dgVoodoo.conf");
                if (File.Exists(dgPath))
                {
                    string dg = ReadLatin1(dgPath);
                    string fsVal = ReadSectionKey(dg, "General", "FullScreenMode", "true");
                    bool fs = !string.Equals(fsVal, "false", StringComparison.OrdinalIgnoreCase);
                    _rbFullscreen.Checked = fs;
                    _rbWindowed.Checked = !fs;

                    string dxRes = ReadSectionKey(dg, "DirectX", "Resolution", "max");
                    string dxAa = ReadSectionKey(dg, "DirectX", "Antialiasing", "4x");
                    string dxVram = ReadSectionKey(dg, "DirectX", "VRAM", "1024");

                    // Очищаем возможный старый пользовательский пункт
                    while (_cmbRender3D.Items.Count > _render3DPresets.Length)
                        _cmbRender3D.Items.RemoveAt(_cmbRender3D.Items.Count - 1);
                    _custom3DRes = _custom3DAa = _custom3DVram = null;

                    int matched = -1;
                    if (string.Equals(dxRes, "max", StringComparison.OrdinalIgnoreCase) &&
                        string.Equals(dxVram, "1024", StringComparison.OrdinalIgnoreCase) &&
                        (string.Equals(dxAa, "4x", StringComparison.OrdinalIgnoreCase) || string.Equals(dxAa, "8x", StringComparison.OrdinalIgnoreCase)))
                    {
                        matched = 0;
                    }
                    else
                    {
                        for (int i = 1; i < _render3DPresets.Length; i++)
                        {
                            if (string.Equals(_render3DPresets[i].Item2, dxRes, StringComparison.OrdinalIgnoreCase) &&
                                string.Equals(_render3DPresets[i].Item3, dxAa, StringComparison.OrdinalIgnoreCase) &&
                                string.Equals(_render3DPresets[i].Item4, dxVram, StringComparison.OrdinalIgnoreCase))
                            {
                                matched = i;
                                break;
                            }
                        }
                    }

                    if (matched >= 0)
                    {
                        _cmbRender3D.SelectedIndex = matched;
                    }
                    else
                    {
                        // P1-20: показываем пользовательский профиль без скрытой подмены
                        _custom3DRes = dxRes;
                        _custom3DAa = dxAa;
                        _custom3DVram = dxVram;
                        _cmbRender3D.Items.Add(string.Format("Пользовательский ({0}, MSAA: {1}, VRAM: {2})", dxRes, dxAa, dxVram));
                        _cmbRender3D.SelectedIndex = _cmbRender3D.Items.Count - 1;
                    }
                }

                string dxgiOn = Path.Combine(_gameDir, "dxgi.dll");
                string dxgiOff = dxgiOn + ".disabled";
                bool hasOn = File.Exists(dxgiOn);
                bool hasOff = File.Exists(dxgiOff);
                if (hasOn && hasOff)
                {
                    _chkReshade.Enabled = false;
                    _chkReshade.Checked = true;
                    SetStatus("Внимание: в Game есть одновременно dxgi.dll и dxgi.dll.disabled — удалите лишний файл.", true);
                }
                else if (hasOn)
                {
                    _chkReshade.Enabled = true;
                    _chkReshade.Checked = true;
                }
                else if (hasOff)
                {
                    _chkReshade.Enabled = true;
                    _chkReshade.Checked = false;
                }
                else
                {
                    _chkReshade.Enabled = false;
                    _chkReshade.Checked = false;
                }

                UpdateRenderHint();
                if (!(hasOn && hasOff))
                {
                    string isoInfo = _isoPath != null ? "CD-образ найден" : "CD-образ не найден (потребуется подключённый диск)";
                    SetStatus("Готово к запуску  •  " + isoInfo);
                }
                _settingsDirty = false;
            }
            catch (Exception ex)
            {
                SetStatus("Ошибка чтения конфигов: " + ex.Message, true);
            }
            finally
            {
                _loadingUi = false;
            }
        }

        internal static string ReadSectionKey(string content, string section, string key, string defVal)
        {
            var sm = Regex.Match(content, @"(?ms)^[ \t]*\[" + Regex.Escape(section) + @"\][ \t]*\r?\n(.*?)(?=^[ \t]*\[|\z)");
            if (!sm.Success) return defVal;
            var km = Regex.Match(sm.Groups[1].Value, @"(?mi)^[ \t]*" + Regex.Escape(key) + @"[ \t]*=[ \t]*([^\r\n]*)");
            return km.Success ? km.Groups[1].Value.Trim() : defVal;
        }

        internal static string ReplaceSectionKeyStrict(string content, string section, string key, string value)
        {
            var sm = Regex.Match(content, @"(?ms)(^[ \t]*\[" + Regex.Escape(section) + @"\][ \t]*\r?\n)(.*?)(?=^[ \t]*\[|\z)");
            if (!sm.Success)
                throw new InvalidOperationException("Секция [" + section + "] не найдена в dgVoodoo.conf.");
            string body = sm.Groups[2].Value;
            string keyPat = @"(?mi)^([ \t]*" + Regex.Escape(key) + @"[ \t]*=[ \t]*)[^\r\n]*";
            var matches = Regex.Matches(body, keyPat);
            if (matches.Count != 1)
                throw new InvalidOperationException("Параметр '" + key + "' в [" + section + "] найден " + matches.Count + " раз(а).");
            string updatedBody = Regex.Replace(body, keyPat, "${1}" + value);
            return content.Substring(0, sm.Groups[2].Index) + updatedBody + content.Substring(sm.Groups[2].Index + sm.Groups[2].Length);
        }

        private static Encoding Latin1
        {
            get { return Encoding.GetEncoding(28591); }
        }

        private static string ReadLatin1(string path)
        {
            string s = Latin1.GetString(File.ReadAllBytes(path));
            if (s.Length >= 3 && s[0] == (char)0xEF && s[1] == (char)0xBB && s[2] == (char)0xBF)
                s = s.Substring(3);
            return s;
        }

        private static int ReadIntIni(string content, string key, int defVal)
        {
            var m = Regex.Match(content, @"(?mi)^[ \t]*" + Regex.Escape(key) + @"[ \t]+(\d+)");
            int val;
            return m.Success && int.TryParse(m.Groups[1].Value, out val) ? val : defVal;
        }

        private static string ReplaceFlatKeyStrict(string content, string key, string value, string sepPattern)
        {
            string pat = @"(?mi)^([ \t]*" + Regex.Escape(key) + sepPattern + @")[^\r\n]*";
            var matches = Regex.Matches(content, pat);
            if (matches.Count != 1)
                throw new InvalidOperationException("Параметр '" + key + "' найден " + matches.Count + " раз(а) вместо 1.");
            return Regex.Replace(content, pat, "${1}" + value);
        }

        private bool SaveSettingsInternal(bool showSuccessToast)
        {
            if (IsGameRunning())
            {
                MessageBox.Show("Закройте запущенную игру (ENGINE.exe) перед сменой настроек графики.",
                    "Игра запущена", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return false;
            }

            using (var mutex = new Mutex(false, @"Local\GoldenReachGraphicsSettings"))
            {
                bool locked = false;
                string movedReshadeFrom = null;
                string movedReshadeTo = null;
                try
                {
                    try { locked = mutex.WaitOne(2000); }
                    catch (AbandonedMutexException) { locked = true; }
                    if (!locked)
                        throw new InvalidOperationException("Настройки графики уже сохраняются другим окном.");

                    var ui = _uiScales[Math.Max(0, _cmbUiScale.SelectedIndex)];
                    string res3d, aa3d, vram3d;
                    int rIdx = Math.Max(0, _cmbRender3D.SelectedIndex);
                    if (rIdx < _render3DPresets.Length)
                    {
                        var p = _render3DPresets[rIdx];
                        res3d = p.Item2;
                        vram3d = p.Item4;
                        if (string.Equals(p.Item3, "AUTO", StringComparison.OrdinalIgnoreCase))
                        {
                            Rectangle scr = Screen.FromControl(this).Bounds;
                            aa3d = (scr.Width >= 3840 || scr.Height >= 2160) ? "4x" : "8x";
                        }
                        else
                        {
                            aa3d = p.Item3;
                        }
                    }
                    else
                    {
                        res3d = _custom3DRes ?? "max";
                        aa3d = _custom3DAa ?? "4x";
                        vram3d = _custom3DVram ?? "1024";
                    }

                    bool fs = _rbFullscreen.Checked;
                    string modeStr = fs ? "true" : "false";
                    string attrs = fs ? "fake" : "";

                    string iniPath = Path.Combine(_gameDir, "engine.ini");
                    string dgPath = Path.Combine(_gameDir, "dgVoodoo.conf");
                    if (!File.Exists(iniPath) || !File.Exists(dgPath))
                        throw new FileNotFoundException("Отсутствует engine.ini или dgVoodoo.conf в папке Game.");

                    // Предпроверка состояния ReShade до любых записей (P1-27)
                    string dxgiOn = Path.Combine(_gameDir, "dxgi.dll");
                    string dxgiOff = dxgiOn + ".disabled";
                    bool hasOn = File.Exists(dxgiOn);
                    bool hasOff = File.Exists(dxgiOff);
                    if (_chkReshade.Enabled && hasOn && hasOff)
                        throw new InvalidOperationException("В папке Game одновременно присутствуют dxgi.dll и dxgi.dll.disabled.");

                    string ini = ReadLatin1(iniPath);
                    ini = ReplaceFlatKeyStrict(ini, "WINDOW_WIDTH", ui.Item2.ToString(), @"[ \t]+");
                    ini = ReplaceFlatKeyStrict(ini, "WINDOW_HEIGHT", ui.Item3.ToString(), @"[ \t]+");
                    ini = ReplaceFlatKeyStrict(ini, "WINDOW_MODE", "0", @"[ \t]+");
                    ini = ReplaceFlatKeyStrict(ini, "BPP", "16", @"[ \t]+");

                    // Строгая секционная запись в dgVoodoo.conf (секция [Glide] не затрагивается, P1-19!)
                    string dg = ReadLatin1(dgPath);
                    dg = ReplaceSectionKeyStrict(dg, "General", "OutputAPI", "d3d11_fl11_0");
                    dg = ReplaceSectionKeyStrict(dg, "General", "FullScreenMode", modeStr);
                    dg = ReplaceSectionKeyStrict(dg, "General", "CaptureMouse", modeStr);
                    dg = ReplaceSectionKeyStrict(dg, "General", "CenterAppWindow", "false");
                    dg = ReplaceSectionKeyStrict(dg, "GeneralExt", "FullscreenAttributes", attrs);
                    dg = ReplaceSectionKeyStrict(dg, "GeneralExt", "SystemHookFlags", "gdi");
                    dg = ReplaceSectionKeyStrict(dg, "GeneralExt", "FPSLimit", "60");
                    dg = ReplaceSectionKeyStrict(dg, "DirectX", "VRAM", vram3d);
                    dg = ReplaceSectionKeyStrict(dg, "DirectX", "Resolution", res3d);
                    dg = ReplaceSectionKeyStrict(dg, "DirectX", "Antialiasing", aa3d);
                    dg = ReplaceSectionKeyStrict(dg, "DirectX", "AppControlledScreenMode", modeStr);
                    dg = ReplaceSectionKeyStrict(dg, "DirectXExt", "ExtraEnumeratedResolutions", "1920x1080@60, 2560x1440@60, 3440x1440@60, 3840x2160@60, max@60");

                    // Сначала переключаем ReShade (легко откатить при сбое записи конфигов)
                    if (_chkReshade.Enabled)
                    {
                        if (_chkReshade.Checked && !hasOn && hasOff)
                        {
                            File.Move(dxgiOff, dxgiOn);
                            movedReshadeFrom = dxgiOff;
                            movedReshadeTo = dxgiOn;
                        }
                        else if (!_chkReshade.Checked && hasOn && !hasOff)
                        {
                            File.Move(dxgiOn, dxgiOff);
                            movedReshadeFrom = dxgiOn;
                            movedReshadeTo = dxgiOff;
                        }
                    }

                    // Сохраняем исходные байты для полного отката с явным протоколированием сбоя отката
                    byte[] origIniBytes = File.ReadAllBytes(iniPath);
                    byte[] origDgBytes = File.ReadAllBytes(dgPath);
                    bool configsWritten = false;
                    try
                    {
                        WriteTwoConfigsTransactional(iniPath, dgPath, ini, dg);
                        configsWritten = true;
                        string iniErr;
                        if (!TrySaveLauncherIni(out iniErr))
                            throw new IOException("Не удалось записать GoldenReach_Launcher.ini: " + iniErr);
                    }
                    catch (Exception saveEx)
                    {
                        var rbErrors = new List<string>();
                        if (configsWritten)
                        {
                            try { File.WriteAllBytes(iniPath, origIniBytes); }
                            catch (Exception e1) { rbErrors.Add("engine.ini: " + e1.Message); }
                            try { File.WriteAllBytes(dgPath, origDgBytes); }
                            catch (Exception e2) { rbErrors.Add("dgVoodoo.conf: " + e2.Message); }
                        }
                        if (rbErrors.Count > 0)
                            throw new IOException(saveEx.Message + " | Ошибка отката конфигов: " + string.Join("; ", rbErrors), saveEx);
                        throw;
                    }

                    _settingsDirty = false;
                    string msg = string.Format("Сохранено: UI {0}x{1}, 3D {2} (MSAA: {3}), {4}, ReShade: {5}.",
                        ui.Item2, ui.Item3, res3d, aa3d, fs ? "полный экран" : "окно", _chkReshade.Checked ? "Вкл" : "Выкл");
                    SetStatus(msg);
                    if (showSuccessToast)
                        MessageBox.Show(msg, "Настройки сохранены", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return true;
                }
                catch (Exception ex)
                {
                    string extraRb = "";
                    if (movedReshadeFrom != null && movedReshadeTo != null && File.Exists(movedReshadeTo) && !File.Exists(movedReshadeFrom))
                    {
                        try { File.Move(movedReshadeTo, movedReshadeFrom); }
                        catch (Exception rbEx) { extraRb = " | Ошибка отката ReShade: " + rbEx.Message; }
                    }
                    SetStatus("Ошибка сохранения настроек: " + ex.Message + extraRb, true);
                    MessageBox.Show("Не удалось сохранить настройки:\n" + ex.Message + extraRb, "Ошибка", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return false;
                }
                finally
                {
                    if (locked)
                    {
                        try { mutex.ReleaseMutex(); } catch { }
                    }
                }
            }
        }

        private static void WriteTwoConfigsTransactional(string iniPath, string dgPath, string iniContent, string dgContent)
        {
            string suffix = ".tmp-" + Guid.NewGuid().ToString("N");
            string tmpIni = iniPath + suffix;
            string tmpDg = dgPath + suffix;
            string bakIni = tmpIni + ".bak";
            try
            {
                File.WriteAllBytes(tmpIni, Latin1.GetBytes(iniContent));
                File.WriteAllBytes(tmpDg, Latin1.GetBytes(dgContent));
                File.Replace(tmpIni, iniPath, bakIni);
                try
                {
                    File.Replace(tmpDg, dgPath, null);
                }
                catch
                {
                    try { File.Replace(bakIni, iniPath, null); } catch { }
                    throw;
                }
                try { if (File.Exists(bakIni)) File.Delete(bakIni); } catch { }
            }
            finally
            {
                try { if (File.Exists(tmpIni)) File.Delete(tmpIni); } catch { }
                try { if (File.Exists(tmpDg)) File.Delete(tmpDg); } catch { }
            }
        }

        private void OnApplySettings(object sender, EventArgs e)
        {
            SaveSettingsInternal(true);
        }

        private async void OnPlayClicked(object sender, EventArgs e)
        {
            if (IsGameRunning())
            {
                MessageBox.Show("Игра ENGINE.exe уже запущена.", "Игра уже работает", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            if (_settingsDirty && !SaveSettingsInternal(false))
                return;

            _btnPlay.Enabled = false;
            SetStatus("Подготовка к запуску...");
            try
            {
                if (_isoPath != null)
                {
                    SetStatus("Подключение оригинального CD-образа игры...");
                    var mount = await Task.Run(() => TryMountIso(_isoPath));
                    if (!mount.Item1)
                    {
                        SetStatus("Не удалось автоматически подключить CD-образ: " + mount.Item2, true);
                        var ans = MessageBox.Show(
                            "Не удалось автоматически подключить образ диска:\n" + mount.Item2 +
                            "\n\nОткройте папку DiscImage, нажмите правой кнопкой по Sea.Dogs.RUS.data.iso -> «Подключить».\n\nЗапустить игру всё равно?",
                            "Подключение CD-образа",
                            MessageBoxButtons.YesNo,
                            MessageBoxIcon.Warning);
                        if (ans != DialogResult.Yes) return;
                    }
                }

                string savesDir = Path.Combine(_gameDir, "RESOURCE", "SAVES");
                try { Directory.CreateDirectory(savesDir); } catch { }

                var psi = new ProcessStartInfo
                {
                    FileName = Path.Combine(_gameDir, "ENGINE.exe"),
                    WorkingDirectory = _gameDir,
                    UseShellExecute = true,
                };
                using (Process proc = Process.Start(psi))
                {
                    if (proc != null && _gamepad != null)
                    {
                        try { _gamepad.SetTargetProcessId(proc.Id); } catch { }
                    }
                }
                string gpHint = _chkGamepad.Checked ? "  •  Геймпад активен (не закрывайте лаунчер)" : "";
                SetStatus("Игра запущена! Приятного плавания по Золотому Пределу." + gpHint);
            }
            catch (Exception ex)
            {
                SetStatus("Ошибка запуска: " + ex.Message, true);
                MessageBox.Show("Не удалось запустить ENGINE.exe:\n" + ex.Message, "Ошибка запуска", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
            finally
            {
                _btnPlay.Enabled = true;
            }
        }

        private static Tuple<bool, string> TryMountIso(string isoPath)
        {
            try
            {
                string script =
                    "$ErrorActionPreference='Stop'; " +
                    "$iso=(Resolve-Path -LiteralPath $env:GR_ISO_PATH).Path; " +
                    "$img=Get-DiskImage -ImagePath $iso; " +
                    "if(-not $img.Attached){ $img=Mount-DiskImage -ImagePath $iso -PassThru; Start-Sleep -Milliseconds 700 }; " +
                    "$vol=$img | Get-Volume -ErrorAction SilentlyContinue; " +
                    "$dl=if($vol -and $vol.DriveLetter){ ($vol.DriveLetter + ':') } else { $null }; " +
                    "if(-not $dl -and $img.DevicePath -match 'CDROM(\\d+)$'){ " +
                    "  $dev='\\Device\\CdRom'+$Matches[1]; " +
                    "  Add-Type -Namespace K32 -Name Dos -MemberDefinition '[DllImport(\"kernel32.dll\",CharSet=CharSet.Unicode)]public static extern uint QueryDosDevice(string n,System.Text.StringBuilder b,uint l);[DllImport(\"kernel32.dll\",CharSet=CharSet.Unicode)]public static extern bool DefineDosDevice(uint f,string d,string t);[DllImport(\"kernel32.dll\",CharSet=CharSet.Unicode)]public static extern uint GetDriveType(string r);'; " +
                    "  $sb=New-Object System.Text.StringBuilder 4096; " +
                    "  foreach($c in 'RTUVWXYZDEFGHIJKLMN'.ToCharArray()){ $cand=$c+':'; $sb.Clear()|Out-Null; if([K32.Dos]::QueryDosDevice($cand,$sb,4096) -gt 0 -and $sb.ToString().ToLower() -eq $dev.ToLower()){ $dl=$cand; break } }; " +
                    "  if(-not $dl){ foreach($c in 'RTUVWXYZ'.ToCharArray()){ $cand=$c+':'; $sb.Clear()|Out-Null; if([K32.Dos]::QueryDosDevice($cand,$sb,4096) -eq 0 -and [K32.Dos]::GetDriveType($cand+'\\') -eq 1){ if([K32.Dos]::DefineDosDevice(9,$cand,$dev)){ $dl=$cand; break } } } } " +
                    "}; " +
                    "if($dl -and (Test-Path ($dl + '\\'))){ Write-Output ('OK:' + $dl) } else { throw 'Не удалось назначить букву CD-диску.' }";

                var psi = new ProcessStartInfo
                {
                    FileName = "powershell.exe",
                    Arguments = "-NoLogo -NoProfile -ExecutionPolicy Bypass -Command \"" + script.Replace("\"", "\\\"") + "\"",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                };
                psi.EnvironmentVariables["GR_ISO_PATH"] = isoPath;
                using (var proc = Process.Start(psi))
                {
                    if (proc == null) return Tuple.Create(false, "Не удалось запустить PowerShell.");
                    // P1-28: асинхронное чтение stdout/stderr ДО WaitForExit, чтобы таймаут 15с реально срабатывал!
                    var outTask = Task.Run(() => proc.StandardOutput.ReadToEnd());
                    var errTask = Task.Run(() => proc.StandardError.ReadToEnd());
                    if (!proc.WaitForExit(15000))
                    {
                        try { proc.Kill(); } catch { }
                        return Tuple.Create(false, "Превышено время ожидания подключения ISO (15 сек).");
                    }
                    Task.WaitAll(new Task[] { outTask, errTask }, 2000);
                    string stdout = outTask.IsCompleted ? outTask.Result.Trim() : "";
                    string stderr = errTask.IsCompleted ? errTask.Result.Trim() : "";
                    if (proc.ExitCode == 0 && stdout.Contains("OK:"))
                        return Tuple.Create(true, stdout);
                    return Tuple.Create(false, string.IsNullOrEmpty(stderr) ? "Код выхода " + proc.ExitCode : stderr);
                }
            }
            catch (Exception ex)
            {
                return Tuple.Create(false, ex.Message);
            }
        }

        private void OnOpenSaves(object sender, EventArgs e)
        {
            string saves = Path.Combine(_gameDir, "RESOURCE", "SAVES");
            Directory.CreateDirectory(saves);
            using (Process.Start("explorer.exe", "\"" + saves + "\"")) { }
        }

        internal static string DetectInstalledGameVersion(string gameDir)
        {
            string verFile = Path.Combine(gameDir, "golden_reach_version.json");
            if (File.Exists(verFile))
            {
                try
                {
                    string j = File.ReadAllText(verFile, Encoding.UTF8);
                    var m = Regex.Match(j, "\"version\"\\s*:\\s*\"([^\"]+)\"");
                    if (m.Success) return m.Groups[1].Value.Trim();
                }
                catch { }
            }
            // Проверяем реальные маркеры мода (отклоняем чистую Sea Dogs 2000!)
            string shipsIdf = Path.Combine(gameDir, "RESOURCE", "WORLDS", "Ships.idf");
            string zlatokryl = Path.Combine(gameDir, "RESOURCE", "DESC", "gr_zlatokryl.def");
            if (!File.Exists(shipsIdf) || !File.Exists(zlatokryl))
                return null;

            // Распознавание штатных релизов v4.0.1 и v4.1 (вышедших до введения golden_reach_version.json)
            string ctrlPath = Path.Combine(gameDir, "RESOURCE", "INI", "controls.ini");
            string dgPath = Path.Combine(gameDir, "dgVoodoo.conf");
            bool hasF5 = File.Exists(ctrlPath) && ReadLatin1(ctrlPath).Contains("114,116");
            bool has4k = File.Exists(dgPath) && ReadLatin1(dgPath).Contains("3840x2160@60");
            if (hasF5 && has4k) return "v4.1";
            if (hasF5) return "v4.0.1";
            return "v3.1+";
        }

        private static string ComputeSha256(string filePath)
        {
            using (var sha = SHA256.Create())
            using (var fs = File.OpenRead(filePath))
            {
                byte[] hash = sha.ComputeHash(fs);
                var sb = new StringBuilder(hash.Length * 2);
                foreach (byte b in hash) sb.Append(b.ToString("x2"));
                return sb.ToString();
            }
        }

        private async void OnApplyPatch(object sender, EventArgs e)
        {
            if (IsGameRunning())
            {
                MessageBox.Show("Закройте игру перед установкой патча.", "Игра запущена", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            string installedVer = DetectInstalledGameVersion(_gameDir);
            if (installedVer == null)
            {
                MessageBox.Show("Папка Game не содержит установленной сборки «Золотой Предел» (не найден gr_zlatokryl.def).",
                    "Неподходящая база", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            using (var dlg = new OpenFileDialog())
            {
                dlg.Title = "Выберите архив дельта-патча (.zip)";
                dlg.Filter = "ZIP-архивы патчей (*.zip)|*.zip|Все файлы (*.*)|*.*";
                if (dlg.ShowDialog(this) != DialogResult.OK) return;

                string zipPath = dlg.FileName;
                _btnPatch.Enabled = false;
                _btnPlay.Enabled = false;
                SetStatus("Проверка и установка патча из " + Path.GetFileName(zipPath) + "...");
                try
                {
                    var result = await Task.Run(() => ExtractPatchZipTransactional(zipPath, _gameDir, _rootDir, installedVer));
                    LoadCurrentSettings();
                    string note = result.Item2 ? "\nЛаунчер обновлён — перезапустите его для применения новой версии." : "";
                    SetStatus("Патч установлен успешно! Обновлено файлов: " + result.Item1);
                    MessageBox.Show("Обновление успешно установлено!\nОбновлено файлов: " + result.Item1 + note,
                        "Патч применён", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                catch (Exception ex)
                {
                    SetStatus("Ошибка установки патча: " + ex.Message, true);
                    MessageBox.Show("Не удалось применить патч:\n" + ex.Message, "Ошибка патча", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                finally
                {
                    _btnPatch.Enabled = true;
                    _btnPlay.Enabled = true;
                }
            }
        }

        internal static bool IsPathInsideDir(string fullPath, string fullBaseDir)
        {
            string prefix = fullBaseDir.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar;
            return fullPath.StartsWith(prefix, StringComparison.OrdinalIgnoreCase);
        }

        private static Tuple<int, bool> ExtractPatchZipTransactional(string zipPath, string gameDir, string rootDir, string installedVer)
        {
            using (var mutex = new Mutex(false, @"Local\GoldenReachGraphicsSettings"))
            {
                bool locked = false;
                try
                {
                    try { locked = mutex.WaitOne(2000); }
                    catch (AbandonedMutexException) { locked = true; }
                    if (!locked)
                        throw new InvalidOperationException("Параллельно сохраняются настройки графики. Повторите попытку.");

                    string fullGame = Path.GetFullPath(gameDir);
                    string fullRoot = Path.GetFullPath(rootDir);
                    string selfExe = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);

                    var plan = new List<Tuple<ZipArchiveEntry, string, bool, string>>(); // entry, dest, isSelf, expectedSha256
                    var expectedHashes = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
                    var expectedRootHashes = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
                    var seenGameKeys = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    var seenRootKeys = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    long totalBytes = 0;

                    using (var archive = ZipFile.OpenRead(zipPath))
                    {
                        // P0-04: patch_manifest.json ОБЯЗАТЕЛЕН; двусторонняя проверка полноты files_sha256 и root_files_sha256!
                        var mfEntry = archive.GetEntry("patch_manifest.json");
                        if (mfEntry == null)
                            throw new InvalidOperationException("В архиве отсутствует обязательный patch_manifest.json — установка отменена.");

                        using (var sr = new StreamReader(mfEntry.Open(), Encoding.UTF8))
                        {
                            string mfJson = sr.ReadToEnd();
                            var mMin = Regex.Match(mfJson, "\"min_base_version\"\\s*:\\s*\"([^\"]+)\"");
                            if (!mMin.Success)
                                throw new InvalidOperationException("В patch_manifest.json не указана min_base_version.");
                            Version vMin = ParseSemver(mMin.Groups[1].Value);
                            Version vInst = ParseSemver(installedVer);
                            if (vMin == null || vInst == null || vInst < vMin)
                                throw new InvalidOperationException(
                                    "Неподходящая версия базы: определена " + (installedVer ?? "неизвестно") +
                                    ", а патч требует минимум " + mMin.Groups[1].Value +
                                    ". Скачайте полную сборку Corsairs_GoldenReach_TestBuild.zip.");

                            var mHashBlock = Regex.Match(mfJson, "\"files_sha256\"\\s*:\\s*\\{([^}]*)\\}");
                            if (!mHashBlock.Success)
                                throw new InvalidOperationException("В patch_manifest.json отсутствует обязательный блок files_sha256.");
                            foreach (Match hm in Regex.Matches(mHashBlock.Groups[1].Value, "\"([^\"]+)\"\\s*:\\s*\"([0-9a-fA-F]{64})\""))
                                expectedHashes[hm.Groups[1].Value.Replace('\\', '/')] = hm.Groups[2].Value.ToLowerInvariant();

                            var mRootBlock = Regex.Match(mfJson, "\"root_files_sha256\"\\s*:\\s*\\{([^}]*)\\}");
                            if (!mRootBlock.Success)
                                throw new InvalidOperationException("В patch_manifest.json отсутствует обязательный блок root_files_sha256.");
                            foreach (Match hm in Regex.Matches(mRootBlock.Groups[1].Value, "\"([^\"]+)\"\\s*:\\s*\"([0-9a-fA-F]{64})\""))
                                expectedRootHashes[hm.Groups[1].Value] = hm.Groups[2].Value.ToLowerInvariant();

                            if (expectedHashes.Count == 0 && expectedRootHashes.Count == 0)
                                throw new InvalidOperationException("В patch_manifest.json нет ни одной записи SHA-256.");
                        }

                        bool hasPatchPrefix = archive.Entries.Any(e => e.FullName.StartsWith("patch_files/", StringComparison.OrdinalIgnoreCase));
                        foreach (var entry in archive.Entries)
                        {
                            if (string.IsNullOrEmpty(entry.Name)) continue;
                            string rel = entry.FullName.Replace('\\', '/');
                            if (rel.Contains("..") || rel.StartsWith("/") || rel.Contains(":"))
                                throw new InvalidOperationException("Обнаружен небезопасный путь в архиве: " + rel);

                            totalBytes += Math.Max(0, entry.Length);
                            if (totalBytes > MaxPatchUncompressedBytes)
                                throw new InvalidOperationException("Суммарный размер патча превышает допустимый лимит 1.5 ГБ.");

                            if (hasPatchPrefix)
                            {
                                if (rel.StartsWith("patch_files/", StringComparison.OrdinalIgnoreCase))
                                {
                                    string sub = rel.Substring("patch_files/".Length);
                                    string dest = Path.GetFullPath(Path.Combine(fullGame, sub.Replace('/', Path.DirectorySeparatorChar)));
                                    if (!IsPathInsideDir(dest, fullGame))
                                        throw new InvalidOperationException("Путь выходит за пределы папки Game: " + rel);
                                    string expHash;
                                    if (!expectedHashes.TryGetValue(sub, out expHash) || string.IsNullOrEmpty(expHash))
                                        throw new InvalidOperationException("В patch_manifest.json отсутствует SHA-256 для " + sub);
                                    seenGameKeys.Add(sub);
                                    plan.Add(Tuple.Create(entry, dest, false, expHash));
                                }
                                else if (!rel.Contains("/") && AllowedRootPatchFiles.Contains(rel))
                                {
                                    string expRootHash;
                                    if (!expectedRootHashes.TryGetValue(rel, out expRootHash) || string.IsNullOrEmpty(expRootHash))
                                        throw new InvalidOperationException("В patch_manifest.json отсутствует SHA-256 для корневого файла " + rel);
                                    bool isLauncherExe = rel.EndsWith(".exe", StringComparison.OrdinalIgnoreCase);
                                    bool selfInRoot = IsPathInsideDir(selfExe, fullRoot);
                                    string dest = (isLauncherExe && selfInRoot)
                                        ? selfExe
                                        : Path.GetFullPath(Path.Combine(fullRoot, rel));
                                    if (!IsPathInsideDir(dest, fullRoot))
                                        throw new InvalidOperationException("Путь выходит за пределы корневой папки: " + rel);
                                    bool isSelf = string.Equals(dest, selfExe, StringComparison.OrdinalIgnoreCase);
                                    seenRootKeys.Add(rel);
                                    plan.Add(Tuple.Create(entry, dest, isSelf, expRootHash));
                                }
                            }
                        }

                        // Двусторонняя сверка полноты: КАЖДЫЙ заявленный в манифесте файл обязан быть в архиве!
                        foreach (string reqKey in expectedHashes.Keys)
                        {
                            if (!seenGameKeys.Contains(reqKey))
                                throw new InvalidOperationException("Архив патча неполон: отсутствует заявленный файл " + reqKey);
                        }
                        foreach (string reqRoot in expectedRootHashes.Keys)
                        {
                            if (!seenRootKeys.Contains(reqRoot))
                                throw new InvalidOperationException("Архив патча неполон: отсутствует заявленный корневой файл " + reqRoot);
                        }

                        if (plan.Count == 0)
                            throw new InvalidOperationException("В выбранном архиве не найдены файлы обновления.");

                        string backupDir = Path.Combine(Path.GetTempPath(), "gr_patch_bak_" + Guid.NewGuid().ToString("N"));
                        Directory.CreateDirectory(backupDir);
                        var backups = new List<Tuple<string, string, bool>>();
                        bool launcherUpdated = false;
                        try
                        {
                            int idx = 0;
                            foreach (var item in plan)
                            {
                                ZipArchiveEntry entry = item.Item1;
                                string dest = item.Item2;
                                bool isSelf = item.Item3;
                                string expHash = item.Item4;

                                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                                if (isSelf)
                                {
                                    string oldPath = dest + ".old";
                                    if (File.Exists(oldPath))
                                    {
                                        File.SetAttributes(oldPath, FileAttributes.Normal);
                                        File.Delete(oldPath);
                                    }
                                    File.Move(dest, oldPath);
                                    backups.Add(Tuple.Create(dest, oldPath, true));
                                    entry.ExtractToFile(dest, true);
                                    if (!string.IsNullOrEmpty(expHash))
                                    {
                                        string gotHash = ComputeSha256(dest);
                                        if (!string.Equals(gotHash, expHash, StringComparison.OrdinalIgnoreCase))
                                            throw new InvalidOperationException("Контрольная сумма SHA-256 не совпала для лаунчера.");
                                    }
                                    launcherUpdated = true;
                                }
                                else
                                {
                                    string bakFile = null;
                                    if (File.Exists(dest))
                                    {
                                        bakFile = Path.Combine(backupDir, (idx++).ToString() + ".bak");
                                        File.Copy(dest, bakFile, true);
                                        File.SetAttributes(dest, FileAttributes.Normal);
                                    }
                                    backups.Add(Tuple.Create(dest, bakFile, false));
                                    entry.ExtractToFile(dest, true);
                                    if (!string.IsNullOrEmpty(expHash))
                                    {
                                        string gotHash = ComputeSha256(dest);
                                        if (!string.Equals(gotHash, expHash, StringComparison.OrdinalIgnoreCase))
                                            throw new InvalidOperationException("Контрольная сумма SHA-256 не совпала для " + Path.GetFileName(dest));
                                    }
                                }
                            }
                            try { Directory.Delete(backupDir, true); } catch { }
                            return Tuple.Create(plan.Count, launcherUpdated);
                        }
                        catch (Exception applyEx)
                        {
                            // P0-06: отслеживаем ошибки отката и НЕ удаляем backupDir, если откат прошёл с ошибкой!
                            var rollbackErrors = new List<string>();
                            for (int i = backups.Count - 1; i >= 0; i--)
                            {
                                var b = backups[i];
                                try
                                {
                                    if (b.Item3 && b.Item2 != null && File.Exists(b.Item2))
                                    {
                                        if (File.Exists(b.Item1)) File.Delete(b.Item1);
                                        File.Move(b.Item2, b.Item1);
                                    }
                                    else if (b.Item2 != null && File.Exists(b.Item2))
                                    {
                                        File.SetAttributes(b.Item1, FileAttributes.Normal);
                                        File.Copy(b.Item2, b.Item1, true);
                                    }
                                    else if (File.Exists(b.Item1))
                                    {
                                        File.Delete(b.Item1);
                                    }
                                }
                                catch (Exception rbEx)
                                {
                                    rollbackErrors.Add(Path.GetFileName(b.Item1) + ": " + rbEx.Message);
                                }
                            }
                            if (rollbackErrors.Count == 0)
                            {
                                try { Directory.Delete(backupDir, true); } catch { }
                                throw new InvalidOperationException(applyEx.Message + " (все изменения безопасно отменены).");
                            }
                            throw new InvalidOperationException(
                                applyEx.Message + "\nВНИМАНИЕ: откат части файлов не удался (" +
                                string.Join("; ", rollbackErrors) + "). Резервные копии сохранены в: " + backupDir);
                        }
                    }
                }
                finally
                {
                    if (locked)
                    {
                        try { mutex.ReleaseMutex(); } catch { }
                    }
                }
            }
        }

        internal static Version ParseSemver(string tag)
        {
            if (string.IsNullOrEmpty(tag)) return null;
            string clean = tag.Trim().TrimStart('v', 'V');
            var m = Regex.Match(clean, @"^(\d+)\.(\d+)(?:\.(\d+))?");
            if (!m.Success) return null;
            int maj = int.Parse(m.Groups[1].Value);
            int min = int.Parse(m.Groups[2].Value);
            int pat = m.Groups[3].Success ? int.Parse(m.Groups[3].Value) : 0;
            return new Version(maj, min, pat);
        }

        private async void OnCheckUpdates(object sender, EventArgs e)
        {
            _btnUpdate.Enabled = false;
            SetStatus("Проверка последних релизов на GitHub...");
            try
            {
                string json = await Task.Run(() =>
                {
                    var req = (HttpWebRequest)WebRequest.Create(ReleasesApiUrl);
                    req.UserAgent = "CorsairsGoldenReachLauncher/4.1.3";
                    req.Timeout = 8000;
                    using (var resp = (HttpWebResponse)req.GetResponse())
                    using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                        return sr.ReadToEnd();
                });
                var mTag = Regex.Match(json, "\"tag_name\"\\s*:\\s*\"([^\"]+)\"");
                var mUrl = Regex.Match(json, "\"html_url\"\\s*:\\s*\"([^\"]+)\"");
                if (!mTag.Success)
                    throw new InvalidOperationException("Некорректный ответ GitHub API (не найден tag_name).");

                string latestTag = mTag.Groups[1].Value;
                string url = mUrl.Success ? mUrl.Groups[1].Value : ReleasesPageUrl;

                Version vCur = ParseSemver(CurrentVersion);
                Version vLatest = ParseSemver(latestTag);
                bool hasNewer = (vCur != null && vLatest != null)
                    ? vLatest > vCur
                    : !string.Equals(latestTag, CurrentVersion, StringComparison.OrdinalIgnoreCase);

                if (!hasNewer)
                {
                    SetStatus("У вас установлена актуальная версия (" + CurrentVersion + ").");
                    MessageBox.Show("Установлена самая свежая версия «Золотого Предела» (" + CurrentVersion + ").",
                        "Обновления", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                else
                {
                    SetStatus("Доступна новая версия: " + latestTag);
                    var ans = MessageBox.Show(
                        "Доступно обновление: " + latestTag + " (установлена " + CurrentVersion + ").\nОткрыть страницу загрузки релиза?",
                        "Найдено обновление", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                    if (ans == DialogResult.Yes)
                        using (Process.Start(url)) { }
                }
            }
            catch (Exception ex)
            {
                SetStatus("Не удалось проверить обновления: " + ex.Message, true);
                var ans = MessageBox.Show(
                    "Не удалось связаться с GitHub (" + ex.Message + ").\nОткрыть страницу релизов в браузере?",
                    "Проверка обновлений", MessageBoxButtons.YesNo, MessageBoxIcon.Information);
                if (ans == DialogResult.Yes)
                    using (Process.Start(ReleasesPageUrl)) { }
            }
            finally
            {
                _btnUpdate.Enabled = true;
            }
        }

        private void OnShowHelp(object sender, EventArgs e)
        {
            string help =
                "УПРАВЛЕНИЕ КЛАВИАТУРОЙ (СОВРЕМЕННАЯ РАСКЛАДКА WASD):\n" +
                "  W / A / S / D     — ходьба на суше / паруса и штурвал в море\n" +
                "  Shift             — бег по городу / шаг x10 в магазине / финт в абордаже\n" +
                "  E или Пробел      — разговор, двери, выход к пирсу; Пробел — залп пушек\n" +
                "  Enter / Tab       — выбрать иконку / переключить иконку команд в море\n" +
                "  Q / C             — режим камеры (море и 1-е лицо на суше) / привязка камеры\n" +
                "  1 / 2 / 3 / 4     — Ядра / Картечь / Книппели / Бомбы\n" +
                "  F1 / F2           — Статус и судовой журнал / Быстрое действие на море\n" +
                "  F3 или F5         — быстрое сохранение  |  F7 или F9 — быстрая загрузка\n" +
                "  Абордаж           — Стрелки (блоки), W/A/S/D (4 удара), Shift (финт)\n" +
                "  ScrollLock        — мгновенно вкл/выкл шейдеры ReShade 6.8\n\n" +
                "СОВЕТ ПО 4K И ПРОИЗВОДИТЕЛЬНОСТИ:\n" +
                "  Для 4K-ТВ с дивана выберите интерфейс 1280x720 + «4K Лёгкий (2x MSAA)».\n" +
                "  Если на 4K хочется максимум плавности — выберите «4K Макс. FPS (без MSAA)».\n\n" +
                "ШКАЛА КЛАССОВ КОРАБЛЕЙ (как в оригинальных «Корсарах»):\n" +
                "  Класс 6 — стартовые лёгкие суда (шлюп, «Златокрыл», барк, 10 пушек).\n" +
                "  Класс 4–3 — бриги, шебеки, корветы, клиперы. Класс 2 — фрегаты.\n" +
                "  Класс 1 — тяжелейшие линкоры и 98-пушечный Архифлагман Предела.";
            MessageBox.Show(help, "Управление и советы — Корсары II: Золотой Предел", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        private void OnShowGamepadMap(object sender, EventArgs e)
        {
            string map =
                "ПОДДЕРЖИВАЕМЫЕ КОНТРОЛЛЕРЫ:\n" +
                "  • Xbox 360 / One / Series X|S, Steam Deck, ROG Ally (XInput, с вибрацией)\n" +
                "  • PlayStation DualSense / DualShock 4 и USB-геймпады (через WinMM)\n" +
                "  • Защита от ложных устройств: контроллер активируется только после нейтрали.\n\n" +
                "ОБЫЧНЫЙ РЕЖИМ (СУША, МОРЕ, ДИАЛОГИ И МЕНЮ):\n" +
                "  Левый стик       — ходьба / паруса и штурвал (W/A/S/D)\n" +
                "  Правый стик      — камера и курсор мыши (R3 — точный курсор 0.42x)\n" +
                "  A (×) / X (□)    — Действие, реплики, залп (Пробел)  /  Команды, подтвердить (Enter)\n" +
                "  B (○) / Y (△)    — Назад, пауза (Esc)  /  Быстрое действие на море (F2)\n" +
                "  RT (R2)          — ЛКМ (клик в меню, карте, верфи; камера вперёд + вибрация)\n" +
                "  LT (L2)          — Бег / шаг x10 (Shift); LT + Крестовина = Стрелки\n" +
                "  LB / RB (L1/R1)  — Переключение иконок в море (Tab)  /  Ускорение времени (R)\n" +
                "  L3               — Режим камеры в море и 1-е лицо на суше (Q)\n" +
                "  Крестовина       — ↑ Ядра (1) • → Картечь (2) • ↓ Книппели (3) • ← Бомбы (4)\n" +
                "  Back (Share/Pad) — Судовой журнал, Статус, Карта и Сохранения (F1)\n\n" +
                "КОМБИНАЦИИ (удерживая Back / Share):\n" +
                "  Back + LB / RB   — Быстрое сохранение (F5 + вибро) / Быстрая загрузка (F9)\n" +
                "  Back + Y (удерж.)— Подзорная труба (Ctrl, пока удерживаете)\n" +
                "  Back + X / A / B — Камера (Q) / Привязать камеру (C) / ReShade (ScrollLock)\n" +
                "  Back + RT        — Правый клик мыши (ПКМ)\n" +
                "  Back + Start     — ПЕРЕКЛЮЧИТЬ «ОБЫЧНЫЙ РЕЖИМ ↔ РЕЖИМ АБОРДАЖА»\n\n" +
                "РЕЖИМ АБОРДАЖА (включается по Back + Start):\n" +
                "  LB / RB          — Левый блок (←) / Правый блок (→)\n" +
                "  Y / X / A / B    — 4 удара (W / A / S / D)   |   LT — Финт (Shift)";
            MessageBox.Show(map, "Схема геймпада — Золотой Предел " + CurrentVersion, MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        internal static string RunLauncherSelfTest()
        {
            if (IsPathInsideDir(@"C:\Games\GoldenReach\GameEvil\x.dll", @"C:\Games\GoldenReach\Game"))
                throw new InvalidOperationException("ZipSlip sibling bypass!");
            if (!IsPathInsideDir(@"C:\Games\GoldenReach\Game\RESOURCE\a.txt", @"C:\Games\GoldenReach\Game"))
                throw new InvalidOperationException("ZipSlip false negative!");

            Version v41 = ParseSemver("v4.1");
            Version v411 = ParseSemver("v4.1.1");
            if (!(v411 > v41))
                throw new InvalidOperationException("SemVer comparison failed!");

            // P1-19: проверяем строгую секционную запись dgVoodoo.conf (не трогает [Glide]!)
            string sampleDg = "[Glide]\r\nResolution = max\r\nAntialiasing = 8x\r\n\r\n[DirectX]\r\nVRAM = 1024\r\nResolution = max\r\nAntialiasing = 8x\r\n";
            string patchedDg = ReplaceSectionKeyStrict(sampleDg, "DirectX", "Resolution", "3840x2160");
            patchedDg = ReplaceSectionKeyStrict(patchedDg, "DirectX", "Antialiasing", "2x");
            if (ReadSectionKey(patchedDg, "Glide", "Resolution", "") != "max" ||
                ReadSectionKey(patchedDg, "Glide", "Antialiasing", "") != "8x" ||
                ReadSectionKey(patchedDg, "DirectX", "Resolution", "") != "3840x2160" ||
                ReadSectionKey(patchedDg, "DirectX", "Antialiasing", "") != "2x")
                throw new InvalidOperationException("P1-19 FAILED: section INI update leaked into [Glide]!");

            // Проверка атомарной записи INI
            string tmpIni = Path.Combine(Path.GetTempPath(), "gr_test_launcher_" + Guid.NewGuid().ToString("N") + ".ini");
            string err;
            if (!WriteAtomicUtf8(tmpIni, "[Launcher]\r\nGamepadEnabled=0\r\n", out err) || !File.Exists(tmpIni))
                throw new InvalidOperationException("Atomic INI write failed: " + err);
            File.Delete(tmpIni);

            return "LAUNCHER_V413_OK(ZipSlip=OK,SemVer=OK,SectionIni=OK,AtomicIni=OK)";
        }
    }
}
