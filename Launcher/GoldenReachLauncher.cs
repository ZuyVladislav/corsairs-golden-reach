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
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("Корсары II: Золотой Предел — Лаунчер")]
[assembly: AssemblyDescription("Официальный лаунчер ремастера «Корсары II: Золотой Предел» (v4.1 — 4K Ultra HD & Gamepad)")]
[assembly: AssemblyProduct("Корсары II: Золотой Предел")]
[assembly: AssemblyVersion("4.1.0.0")]
[assembly: AssemblyFileVersion("4.1.0.0")]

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
                // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4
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
        private const string CurrentVersion = "v4.1";
        private const long MaxPatchUncompressedBytes = 1500L * 1024L * 1024L;
        private const string ReleasesApiUrl = "https://api.github.com/repos/ZuyVladislav/corsairs-golden-reach/releases/latest";
        private const string ReleasesPageUrl = "https://github.com/ZuyVladislav/corsairs-golden-reach/releases";

        private static readonly HashSet<string> AllowedRootPatchFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "Золотой Предел.exe",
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
        private static readonly Color TextLight = Color.FromArgb(238, 234, 222);
        private static readonly Color TextMuted = Color.FromArgb(166, 178, 198);
        private static readonly Color BtnDark = Color.FromArgb(30, 44, 68);
        private static readonly Color BtnPlayBg = Color.FromArgb(198, 146, 44);
        private static readonly Color BtnPlayText = Color.FromArgb(18, 14, 8);

        private readonly string _rootDir;
        private readonly string _gameDir;
        private readonly string _isoPath;
        private readonly string _launcherIniPath;
        private readonly float _dpi;
        private readonly GamepadBridge _gamepad;
        private readonly System.Windows.Forms.Timer _gamepadUiTimer;

        private ComboBox _cmbUiScale;
        private ComboBox _cmbRender3D;
        private RadioButton _rbFullscreen;
        private RadioButton _rbWindowed;
        private CheckBox _chkReshade;
        private CheckBox _chkGamepad;
        private CheckBox _chkVibration;
        private ComboBox _cmbSensitivity;
        private Label _lblGamepadStatus;
        private Label _lblStatus;
        private Label _lblReshadeHint;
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

        // 100% проверенные широкоформатные UI-режимы (без поломки глобальной карты и STATUS.dll)
        private readonly Tuple<string, int, int>[] _uiScales = new[]
        {
            Tuple.Create("1600 x 900  (16:9 HD+ — Монитор, рекомендуется)", 1600, 900),
            Tuple.Create("1280 x 720  (16:9 — Крупный UI для 4K-ТВ / ноутбука)", 1280, 720),
        };

        // Независимые 3D-пресеты dgVoodoo2: (Метка, dgVoodoo Resolution, Antialiasing, VRAM)
        private readonly Tuple<string, string, string, string>[] _render3DPresets = new[]
        {
            Tuple.Create("Авто (родное разрешение экрана)  •  8x MSAA", "max", "8x", "2048"),
            Tuple.Create("Full HD 1080p  (1920 x 1080)  •  8x MSAA", "1920x1080", "8x", "2048"),
            Tuple.Create("2K QHD 1440p  (2560 x 1440)  •  8x MSAA", "2560x1440", "8x", "2048"),
            Tuple.Create("4K Ultra HD 2160p  (3840 x 2160)  •  4x MSAA", "3840x2160", "4x", "2048"),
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

            using (Graphics g = CreateGraphics())
                _dpi = Math.Max(1.0f, Math.Min(2.5f, g.DpiX / 96f));

            Text = "Корсары II: Золотой Предел — Лаунчер " + CurrentVersion;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.None;
            ClientSize = new Size(S(780), S(626));
            BackColor = BgDark;
            ForeColor = TextLight;
            Font = MakeFont("Segoe UI", 9.2f, FontStyle.Regular);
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

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (_gamepadUiTimer != null)
            {
                _gamepadUiTimer.Stop();
                _gamepadUiTimer.Dispose();
            }
            if (_gamepad != null)
                _gamepad.Dispose();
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
                    {
                        if (st != null) return Image.FromStream(st);
                    }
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
                Size = new Size(S(780), S(204)),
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

                using (var fTitle = MakeFont("Georgia", 23.5f, FontStyle.Bold))
                using (var fSub = MakeFont("Segoe UI", 10.0f, FontStyle.Regular))
                using (var bShadow = new SolidBrush(Color.FromArgb(205, 0, 0, 0)))
                using (var bGold = new SolidBrush(AccentGold))
                using (var bSub = new SolidBrush(TextLight))
                {
                    string sub = "Definitive Edition " + CurrentVersion + "  •  4K Ultra HD 3D  •  Геймпад  •  100% русская озвучка";
                    g.DrawString("КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ", fTitle, bShadow, S(26), S(122));
                    g.DrawString("КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ", fTitle, bGold, S(24), S(120));
                    g.DrawString(sub, fSub, bShadow, S(27), S(167));
                    g.DrawString(sub, fSub, bSub, S(26), S(166));
                }
            };
            Controls.Add(header);

            // Левая карточка: Графика, 4K и ReShade
            var leftCard = CreateCard(new Point(S(22), S(220)), new Size(S(392), S(254)), "ГРАФИКА, 4K ULTRA HD И RESHADE");
            Controls.Add(leftCard);

            var lblUi = new Label
            {
                Text = "Масштаб интерфейса (16:9):",
                Location = new Point(S(16), S(35)),
                Size = new Size(S(360), S(18)),
                ForeColor = TextMuted,
            };
            leftCard.Controls.Add(lblUi);

            _cmbUiScale = CreateDarkCombo(new Point(S(16), S(56)), new Size(S(360), S(26)));
            foreach (var r in _uiScales) _cmbUiScale.Items.Add(r.Item1);
            _cmbUiScale.SelectedIndex = 0;
            _cmbUiScale.SelectedIndexChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_cmbUiScale);

            var lbl3d = new Label
            {
                Text = "Качество 3D-рендера (поддержка 4K-мониторов и 4K-ТВ):",
                Location = new Point(S(16), S(88)),
                Size = new Size(S(360), S(18)),
                ForeColor = TextMuted,
            };
            leftCard.Controls.Add(lbl3d);

            _cmbRender3D = CreateDarkCombo(new Point(S(16), S(109)), new Size(S(360), S(26)));
            foreach (var r in _render3DPresets) _cmbRender3D.Items.Add(r.Item1);
            _cmbRender3D.SelectedIndex = 0;
            _cmbRender3D.SelectedIndexChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_cmbRender3D);

            _rbFullscreen = new RadioButton
            {
                Text = "Полноэкранный (без рамок)",
                Location = new Point(S(16), S(144)),
                Size = new Size(S(216), S(22)),
                ForeColor = TextLight,
                Checked = true,
            };
            _rbWindowed = new RadioButton
            {
                Text = "Оконный режим",
                Location = new Point(S(236), S(144)),
                Size = new Size(S(142), S(22)),
                ForeColor = TextLight,
            };
            _rbFullscreen.CheckedChanged += MarkSettingsDirty;
            _rbWindowed.CheckedChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_rbFullscreen);
            leftCard.Controls.Add(_rbWindowed);

            _chkReshade = new CheckBox
            {
                Text = "ReShade 6.8 (Bloom, CAS-резкость, цветокоррекция)",
                Location = new Point(S(16), S(172)),
                Size = new Size(S(362), S(22)),
                ForeColor = AccentGold,
                Checked = true,
            };
            _chkReshade.CheckedChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_chkReshade);

            _lblReshadeHint = new Label
            {
                Text = "Для 4K-ТВ с дивана выберите UI 1280x720 + 4K Ultra HD 3D.",
                Location = new Point(S(16), S(195)),
                Size = new Size(S(360), S(17)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.2f, FontStyle.Regular),
            };
            leftCard.Controls.Add(_lblReshadeHint);

            _btnApply = CreateActionButton("Сохранить настройки", new Point(S(16), S(214)), new Size(S(360), S(30)), false);
            _btnApply.Click += OnApplySettings;
            leftCard.Controls.Add(_btnApply);

            // Правая карточка: Запуск и обслуживание
            var rightCard = CreateCard(new Point(S(428), S(220)), new Size(S(330), S(254)), "ЗАПУСК И ОБСЛУЖИВАНИЕ");
            Controls.Add(rightCard);

            _btnPlay = CreateActionButton("▶   ИГРАТЬ В ЗОЛОТОЙ ПРЕДЕЛ", new Point(S(16), S(38)), new Size(S(298), S(54)), true);
            _btnPlay.Font = MakeFont("Segoe UI", 11.2f, FontStyle.Bold);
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
                Location = new Point(S(16), S(229)),
                Size = new Size(S(298), S(17)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.2f, FontStyle.Regular),
                TextAlign = ContentAlignment.MiddleCenter,
            };
            rightCard.Controls.Add(lblTip);

            // Нижняя карточка на всю ширину: Встроенный геймпад
            var gpCard = CreateCard(new Point(S(22), S(486)), new Size(S(736), S(98)), "ГЕЙМПАД (XBOX / PLAYSTATION DUALSENSE & DS4 / USB)");
            Controls.Add(gpCard);

            _chkGamepad = new CheckBox
            {
                Text = "Включить управление с геймпада во время игры",
                Location = new Point(S(16), S(36)),
                Size = new Size(S(318), S(22)),
                ForeColor = TextLight,
                Checked = true,
            };
            _chkGamepad.CheckedChanged += OnGamepadOptionChanged;
            gpCard.Controls.Add(_chkGamepad);

            _chkVibration = new CheckBox
            {
                Text = "Вибрация (XInput)",
                Location = new Point(S(342), S(36)),
                Size = new Size(S(140), S(22)),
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

            _lblGamepadStatus = new Label
            {
                Text = "○ Поиск геймпада...",
                Location = new Point(S(16), S(66)),
                Size = new Size(S(480), S(22)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.8f, FontStyle.Regular),
                TextAlign = ContentAlignment.MiddleLeft,
            };
            gpCard.Controls.Add(_lblGamepadStatus);

            _btnGamepadMap = CreateActionButton("Схема кнопок геймпада", new Point(S(528), S(62)), new Size(S(192), S(27)), false);
            _btnGamepadMap.Font = MakeFont("Segoe UI", 8.8f, FontStyle.Regular);
            _btnGamepadMap.Click += OnShowGamepadMap;
            gpCard.Controls.Add(_btnGamepadMap);

            // Строка статуса внизу
            _lblStatus = new Label
            {
                Location = new Point(S(22), S(590)),
                Size = new Size(S(736), S(28)),
                ForeColor = TextMuted,
                Font = MakeFont("Segoe UI", 8.8f, FontStyle.Regular),
                TextAlign = ContentAlignment.MiddleLeft,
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

        private void MarkSettingsDirty(object sender, EventArgs e)
        {
            if (!_loadingUi) _settingsDirty = true;
        }

        private Panel CreateCard(Point loc, Size size, string title)
        {
            var p = new Panel { Location = loc, Size = size, BackColor = PanelDark };
            p.Paint += (s, e) =>
            {
                e.Graphics.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
                using (var pen = new Pen(Color.FromArgb(95, BorderGold), 1f))
                    e.Graphics.DrawRectangle(pen, 0, 0, p.Width - 1, p.Height - 1);
                using (var f = MakeFont("Segoe UI", 8.3f, FontStyle.Bold))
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
        }

        private void OnGamepadOptionChanged(object sender, EventArgs e)
        {
            if (_loadingUi) return;
            ApplyGamepadBridgeOptions();
            SaveLauncherIni();
            UpdateGamepadStatusLabel();
        }

        private void ApplyGamepadBridgeOptions()
        {
            if (_gamepad == null) return;
            _gamepad.Enabled = _chkGamepad.Checked;
            _gamepad.VibrationEnabled = _chkVibration.Checked;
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
            if (!_chkGamepad.Checked)
            {
                _lblGamepadStatus.ForeColor = TextMuted;
                _lblGamepadStatus.Text = "○ Геймпад отключён (включите галочку выше для автоопределения).";
                return;
            }
            var st = _gamepad.GetConnectionStatus();
            if (st.Item1)
            {
                _lblGamepadStatus.ForeColor = AccentGreen;
                string suffix = _gamepad.IsGameFocused
                    ? (_gamepad.IsPrecisionMode ? "  •  Активен в игре (точный курсор)" : "  •  Активен в игре")
                    : "  •  Готов (активируется в окне игры)";
                _lblGamepadStatus.Text = "● Подключён: " + st.Item2 + suffix;
            }
            else
            {
                _lblGamepadStatus.ForeColor = TextMuted;
                _lblGamepadStatus.Text = "○ Геймпад не обнаружен — подключите Xbox / DualSense / DualShock / USB.";
            }
        }

        private void LoadLauncherIni()
        {
            if (!File.Exists(_launcherIniPath)) return;
            try
            {
                string txt = File.ReadAllText(_launcherIniPath, Encoding.UTF8);
                var mEn = Regex.Match(txt, @"(?mi)^GamepadEnabled\s*=\s*(\S+)");
                if (mEn.Success) _chkGamepad.Checked = !string.Equals(mEn.Groups[1].Value, "0") && !string.Equals(mEn.Groups[1].Value, "false", StringComparison.OrdinalIgnoreCase);

                var mVib = Regex.Match(txt, @"(?mi)^GamepadVibration\s*=\s*(\S+)");
                if (mVib.Success) _chkVibration.Checked = !string.Equals(mVib.Groups[1].Value, "0") && !string.Equals(mVib.Groups[1].Value, "false", StringComparison.OrdinalIgnoreCase);

                var mSens = Regex.Match(txt, @"(?mi)^GamepadSensitivity\s*=\s*(\d+)");
                int sv;
                if (mSens.Success && int.TryParse(mSens.Groups[1].Value, out sv))
                {
                    int idx = Array.FindIndex(_sensitivities, x => x.Item2 == sv);
                    if (idx >= 0) _cmbSensitivity.SelectedIndex = idx;
                }
            }
            catch { }
        }

        private void SaveLauncherIni()
        {
            try
            {
                int sensIdx = Math.Max(0, Math.Min(_sensitivities.Length - 1, _cmbSensitivity.SelectedIndex));
                string content =
                    "[Launcher]\r\n" +
                    "GamepadEnabled=" + (_chkGamepad.Checked ? "1" : "0") + "\r\n" +
                    "GamepadVibration=" + (_chkVibration.Checked ? "1" : "0") + "\r\n" +
                    "GamepadSensitivity=" + _sensitivities[sensIdx].Item2 + "\r\n";
                File.WriteAllText(_launcherIniPath, content, new UTF8Encoding(false));
            }
            catch { }
        }

        private bool IsGameRunning()
        {
            string engineExe = Path.Combine(_gameDir, "ENGINE.exe");
            foreach (Process p in Process.GetProcessesByName("ENGINE"))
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
                    var mFs = Regex.Match(dg, @"(?mi)^[ \t]*FullScreenMode[ \t]*=[ \t]*(\S+)");
                    bool fs = !mFs.Success || !string.Equals(mFs.Groups[1].Value, "false", StringComparison.OrdinalIgnoreCase);
                    _rbFullscreen.Checked = fs;
                    _rbWindowed.Checked = !fs;

                    // Читаем секцию [DirectX] -> Resolution (чтобы не спутать с [Glide])
                    string dxRes = ReadDirectXKey(dg, "Resolution", "max");
                    int rIdx = Array.FindIndex(_render3DPresets, p => string.Equals(p.Item2, dxRes, StringComparison.OrdinalIgnoreCase));
                    _cmbRender3D.SelectedIndex = rIdx >= 0 ? rIdx : 0;
                }

                string dxgiOn = Path.Combine(_gameDir, "dxgi.dll");
                string dxgiOff = dxgiOn + ".disabled";
                if (File.Exists(dxgiOn))
                {
                    _chkReshade.Enabled = true;
                    _chkReshade.Checked = true;
                }
                else if (File.Exists(dxgiOff))
                {
                    _chkReshade.Enabled = true;
                    _chkReshade.Checked = false;
                }
                else
                {
                    _chkReshade.Enabled = false;
                    _chkReshade.Checked = false;
                    _lblReshadeHint.Text = "ReShade не найден в папке Game (dxgi.dll отсутствует).";
                }

                string isoInfo = _isoPath != null ? "CD-образ найден" : "CD-образ не найден (потребуется подключенный диск)";
                SetStatus("Готово к запуску  •  " + isoInfo);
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

        private static string ReadDirectXKey(string dgContent, string key, string defVal)
        {
            int sec = dgContent.IndexOf("[DirectX]", StringComparison.OrdinalIgnoreCase);
            string sub = sec >= 0 ? dgContent.Substring(sec) : dgContent;
            int nextSec = sub.IndexOf("\n[", 1, StringComparison.Ordinal);
            if (nextSec > 0) sub = sub.Substring(0, nextSec);
            var m = Regex.Match(sub, @"(?mi)^[ \t]*" + Regex.Escape(key) + @"[ \t]*=[ \t]*(\S+)");
            return m.Success ? m.Groups[1].Value.Trim() : defVal;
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

        private static string ReplaceIniKeyStrict(string content, string key, string value, string sepPattern)
        {
            string pat = @"(?mi)^([ \t]*" + Regex.Escape(key) + sepPattern + @")[^\r\n]*";
            if (!Regex.IsMatch(content, pat))
                throw new InvalidOperationException("Параметр '" + key + "' не найден в конфиге.");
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
                try
                {
                    try { locked = mutex.WaitOne(2000); }
                    catch (AbandonedMutexException) { locked = true; }
                    if (!locked)
                        throw new InvalidOperationException("Настройки графики уже сохраняются другим окном.");

                    var ui = _uiScales[Math.Max(0, _cmbUiScale.SelectedIndex)];
                    var r3d = _render3DPresets[Math.Max(0, _cmbRender3D.SelectedIndex)];
                    bool fs = _rbFullscreen.Checked;
                    string modeStr = fs ? "true" : "false";
                    string attrs = fs ? "fake" : "";

                    string iniPath = Path.Combine(_gameDir, "engine.ini");
                    string dgPath = Path.Combine(_gameDir, "dgVoodoo.conf");
                    if (!File.Exists(iniPath) || !File.Exists(dgPath))
                        throw new FileNotFoundException("Отсутствует engine.ini или dgVoodoo.conf в папке Game.");

                    string ini = ReadLatin1(iniPath);
                    ini = ReplaceIniKeyStrict(ini, "WINDOW_WIDTH", ui.Item2.ToString(), @"[ \t]+");
                    ini = ReplaceIniKeyStrict(ini, "WINDOW_HEIGHT", ui.Item3.ToString(), @"[ \t]+");
                    ini = ReplaceIniKeyStrict(ini, "WINDOW_MODE", "0", @"[ \t]+");
                    ini = ReplaceIniKeyStrict(ini, "BPP", "16", @"[ \t]+");

                    string dg = ReadLatin1(dgPath);
                    dg = ReplaceIniKeyStrict(dg, "OutputAPI", "d3d11_fl11_0", @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "FullScreenMode", modeStr, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "AppControlledScreenMode", modeStr, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "FullscreenAttributes", attrs, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "CenterAppWindow", "false", @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "SystemHookFlags", "gdi", @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "CaptureMouse", modeStr, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "VRAM", r3d.Item4, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "Resolution", r3d.Item2, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "Antialiasing", r3d.Item3, @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "ExtraEnumeratedResolutions", "1920x1080@60, 2560x1440@60, 3440x1440@60, 3840x2160@60, max@60", @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "FPSLimit", "60", @"[ \t]*=[ \t]*");

                    WriteTwoConfigsTransactional(iniPath, dgPath, ini, dg);
                    SaveLauncherIni();

                    if (_chkReshade.Enabled)
                    {
                        string dxgiOn = Path.Combine(_gameDir, "dxgi.dll");
                        string dxgiOff = dxgiOn + ".disabled";
                        if (_chkReshade.Checked && !File.Exists(dxgiOn) && File.Exists(dxgiOff))
                            File.Move(dxgiOff, dxgiOn);
                        else if (!_chkReshade.Checked && File.Exists(dxgiOn) && !File.Exists(dxgiOff))
                            File.Move(dxgiOn, dxgiOff);
                    }

                    _settingsDirty = false;
                    string msg = string.Format("Сохранено: UI {0}x{1}, 3D {2} ({3} MSAA), {4}, ReShade: {5}.",
                        ui.Item2, ui.Item3, r3d.Item2, r3d.Item3, fs ? "полный экран" : "окно", _chkReshade.Checked ? "Вкл" : "Выкл");
                    SetStatus(msg);
                    if (showSuccessToast)
                        MessageBox.Show(msg, "Настройки сохранены", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return true;
                }
                catch (Exception ex)
                {
                    SetStatus("Ошибка сохранения настроек: " + ex.Message, true);
                    MessageBox.Show("Не удалось сохранить настройки:\n" + ex.Message, "Ошибка", MessageBoxButtons.OK, MessageBoxIcon.Error);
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
                            "\n\nВы можете открыть папку DiscImage, нажать правой кнопкой по Sea.Dogs.RUS.data.iso -> «Подключить».\n\nЗапустить игру всё равно?",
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
                Process proc = Process.Start(psi);
                if (proc != null && _gamepad != null)
                {
                    try { _gamepad.SetTargetProcessId(proc.Id); } catch { }
                }
                string gpHint = _chkGamepad.Checked ? "  •  Поддержка геймпада активна (не закрывайте лаунчер)" : "";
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
                    string stdout = proc.StandardOutput.ReadToEnd().Trim();
                    string stderr = proc.StandardError.ReadToEnd().Trim();
                    if (!proc.WaitForExit(15000))
                    {
                        try { proc.Kill(); } catch { }
                        return Tuple.Create(false, "Превышено время ожидания подключения ISO.");
                    }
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
            Process.Start("explorer.exe", "\"" + saves + "\"");
        }

        private async void OnApplyPatch(object sender, EventArgs e)
        {
            if (IsGameRunning())
            {
                MessageBox.Show("Закройте игру перед установкой патча.", "Игра запущена", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            if (!File.Exists(Path.Combine(_gameDir, "RESOURCE", "WORLDS", "logo1.avi")))
            {
                MessageBox.Show("Папка Game не похожа на установленную сборку Золотого Предела (v3.1+).",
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
                    var result = await Task.Run(() => ExtractPatchZipTransactional(zipPath, _gameDir, _rootDir));
                    LoadCurrentSettings();
                    string note = result.Item2 ? "\nЛаунчер обновлён — перезапустите его для применения новой версии." : "";
                    SetStatus("Патч установлен успешно! Обновлено файлов: " + result.Item1);
                    MessageBox.Show("Обновление успешно установлено!\nОбновлено файлов: " + result.Item1 + note,
                        "Патч применён", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                catch (Exception ex)
                {
                    SetStatus("Ошибка установки патча (выполнен откат): " + ex.Message, true);
                    MessageBox.Show("Не удалось применить патч (изменения отменены):\n" + ex.Message, "Ошибка патча", MessageBoxButtons.OK, MessageBoxIcon.Error);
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

        private static Tuple<int, bool> ExtractPatchZipTransactional(string zipPath, string gameDir, string rootDir)
        {
            string fullGame = Path.GetFullPath(gameDir);
            string fullRoot = Path.GetFullPath(rootDir);
            string selfExe = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);

            var plan = new List<Tuple<ZipArchiveEntry, string, bool>>();
            long totalBytes = 0;

            using (var archive = ZipFile.OpenRead(zipPath))
            {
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
                            plan.Add(Tuple.Create(entry, dest, false));
                        }
                        else if (!rel.Contains("/") && AllowedRootPatchFiles.Contains(rel))
                        {
                            string dest = Path.GetFullPath(Path.Combine(fullRoot, rel));
                            if (!IsPathInsideDir(dest, fullRoot))
                                throw new InvalidOperationException("Путь выходит за пределы корневой папки: " + rel);
                            bool isSelf = string.Equals(dest, selfExe, StringComparison.OrdinalIgnoreCase);
                            plan.Add(Tuple.Create(entry, dest, isSelf));
                        }
                    }
                    else if (rel.StartsWith("RESOURCE/", StringComparison.OrdinalIgnoreCase) ||
                             rel.StartsWith("MODULES/", StringComparison.OrdinalIgnoreCase))
                    {
                        string dest = Path.GetFullPath(Path.Combine(fullGame, rel.Replace('/', Path.DirectorySeparatorChar)));
                        if (!IsPathInsideDir(dest, fullGame))
                            throw new InvalidOperationException("Путь выходит за пределы папки Game: " + rel);
                        plan.Add(Tuple.Create(entry, dest, false));
                    }
                }

                if (plan.Count == 0)
                    throw new InvalidOperationException("В выбранном архиве не найдены файлы обновления игры (patch_files/ или RESOURCE/).");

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
                        }
                    }
                    try { Directory.Delete(backupDir, true); } catch { }
                    return Tuple.Create(plan.Count, launcherUpdated);
                }
                catch
                {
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
                        catch { }
                    }
                    try { Directory.Delete(backupDir, true); } catch { }
                    throw;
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
                    req.UserAgent = "CorsairsGoldenReachLauncher/4.1";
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
                        Process.Start(url);
                }
            }
            catch (Exception ex)
            {
                SetStatus("Не удалось проверить обновления: " + ex.Message, true);
                var ans = MessageBox.Show(
                    "Не удалось связаться с GitHub (" + ex.Message + ").\nОткрыть страницу релизов в браузере?",
                    "Проверка обновлений", MessageBoxButtons.YesNo, MessageBoxIcon.Information);
                if (ans == DialogResult.Yes)
                    Process.Start(ReleasesPageUrl);
            }
            finally
            {
                _btnUpdate.Enabled = true;
            }
        }

        private void OnShowHelp(object sender, EventArgs e)
        {
            string help =
                "УПРАВЛЕНИЕ КЛАВИАТУРОЙ (WASD):\n" +
                "  W / A / S / D     — ходьба на суше / паруса и штурвал в море\n" +
                "  Shift             — бег по городу\n" +
                "  E или Пробел      — разговор, вход в здания, выход к пирсу, залп пушек\n" +
                "  Enter (в море)    — меню команд (выход на Глобальную карту 26 островов)\n" +
                "  Q / V             — камера от 1-го лица на суше (в городе)\n" +
                "  Tab / C           — переключение камеры в море (3-е / 1-е лицо)\n" +
                "  F1                — меню, судовой журнал, карта, навыки и сохранения\n" +
                "  F3 или F5         — быстрое сохранение  |  F7 или F9 — быстрая загрузка\n" +
                "  ScrollLock        — мгновенно вкл/выкл шейдеры ReShade 6.8\n\n" +
                "СОВЕТ ПО 4K-МОНИТОРАМ И 4K-ТВ:\n" +
                "  Выбирайте 4K Ultra HD 3D (3840x2160, 4x MSAA) и масштаб интерфейса\n" +
                "  1600x900 (монитор) либо 1280x720 (крупный шрифт для 4K-ТВ с дивана).\n\n" +
                "ШКАЛА КЛАССОВ КОРАБЛЕЙ (как в оригинальных «Корсарах»):\n" +
                "  Класс 6 — самые лёгкие стартовые суда (шлюп, «Златокрыл», барк, 10 пушек).\n" +
                "  Класс 4–3 — бриги, шебеки, корветы, клиперы. Класс 2 — фрегаты.\n" +
                "  Класс 1 — тяжелейшие линкоры и 98-пушечный Архифлагман Предела.";
            MessageBox.Show(help, "Управление и советы — Корсары II: Золотой Предел", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        private void OnShowGamepadMap(object sender, EventArgs e)
        {
            string map =
                "ПОДДЕРЖИВАЕМЫЕ ГЕЙМПАДЫ (без сторонних программ):\n" +
                "  • Xbox 360 / One / Series X|S и любые XInput (с вибрацией)\n" +
                "  • PlayStation DualSense (PS5) и DualShock 4 (PS4) по USB / Bluetooth\n" +
                "  • Стандартные USB-геймпады (DirectInput / HID)\n\n" +
                "ОСНОВНАЯ РАСКЛАДКА (СУША, МОРЕ И МЕНЮ):\n" +
                "  Левый стик       — ходьба / паруса и штурвал (W/A/S/D)\n" +
                "  L3 (нажатие)     — переключить бег на суше (Shift)\n" +
                "  Правый стик      — камера в 3D и курсор мыши в меню / верфи / карте\n" +
                "  R3 (нажатие)     — режим точности курсора (обычный / точный 0.42x)\n" +
                "  A (× Крест)      — действие, диалог, вход, выбор команды в море (E)\n" +
                "  B (○ Круг)       — назад / отмена / пауза (Esc)\n" +
                "  X (□ Квадрат)    — залп из пушек в море / действие (Пробел)\n" +
                "  Y (△ Треуг.)     — быстрое действие на море: швартовка / карта (F2)\n" +
                "  RT (R2)          — ЛКМ (клик в меню, выстрел, удар, вибрация)\n" +
                "  LT (L2)          — ПКМ (прицел, камера, блок) + стрелки с крестовиной\n" +
                "  LB / RB (L1/R1)  — камера в море (Tab)  /  ускорение времени x2 (R)\n" +
                "  Крестовина       — 1 Ядра (↑) • 2 Книппели (→) • 3 Картечь (↓) • 4 Бомбы (←)\n" +
                "  Back (Share/Pad) — Судовой журнал, Статус, Карта и Сохранения (F1)\n" +
                "  Start (Options)  — Пауза / Главное меню (Esc)\n\n" +
                "КОМБИНАЦИИ С ДИВАНА (удерживая Back / Share):\n" +
                "  Back + LB (L1)   — Быстрое сохранение (F5) с вибро-подтверждением\n" +
                "  Back + RB (R1)   — Быстрая загрузка (F9)\n" +
                "  Back + A (×)     — Enter (меню команд на море / подтверждение)\n" +
                "  Back + X (□)     — Вид от 1-го лица на суше (Q)\n" +
                "  Back + Y (△)     — Подзорная труба (Ctrl)\n" +
                "  Back + B (○)     — Вкл / Выкл шейдеры ReShade 6.8 (ScrollLock)\n\n" +
                "Важно: не закрывайте окно лаунчера во время игры с геймпада.\n" +
                "При сворачивании игры (Alt-Tab) все кнопки отпускаются автоматически.";
            MessageBox.Show(map, "Схема управления с геймпада — Золотой Предел v4.1", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        internal static string RunLauncherSelfTest()
        {
            if (IsPathInsideDir(@"C:\Games\GoldenReach\GameEvil\x.dll", @"C:\Games\GoldenReach\Game"))
                throw new InvalidOperationException("ZipSlip sibling bypass!");
            if (!IsPathInsideDir(@"C:\Games\GoldenReach\Game\RESOURCE\a.txt", @"C:\Games\GoldenReach\Game"))
                throw new InvalidOperationException("ZipSlip false negative!");
            Version v401 = ParseSemver("v4.0.1");
            Version v41 = ParseSemver("v4.1");
            Version v410 = ParseSemver("v4.10.0");
            if (!(v41 > v401 && v410 > v41))
                throw new InvalidOperationException("SemVer comparison failed!");
            return "LAUNCHER_SELF_TEST_OK(ZipSlip=OK,SemVer=OK)";
        }
    }
}
