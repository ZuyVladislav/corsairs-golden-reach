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
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("Корсары II: Золотой Предел — Лаунчер")]
[assembly: AssemblyDescription("Официальный лаунчер ремастера «Корсары II: Золотой Предел» (v4.0.1)")]
[assembly: AssemblyProduct("Корсары II: Золотой Предел")]
[assembly: AssemblyVersion("4.0.1.0")]
[assembly: AssemblyFileVersion("4.0.1.0")]

namespace GoldenReachLauncher
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            CleanupPreviousSelfUpdate();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new LauncherForm());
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
        private const string CurrentVersion = "v4.0.1";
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
        private static readonly Color TextLight = Color.FromArgb(238, 234, 222);
        private static readonly Color TextMuted = Color.FromArgb(166, 178, 198);
        private static readonly Color BtnDark = Color.FromArgb(30, 44, 68);
        private static readonly Color BtnPlayBg = Color.FromArgb(198, 146, 44);
        private static readonly Color BtnPlayText = Color.FromArgb(18, 14, 8);

        private readonly string _rootDir;
        private readonly string _gameDir;
        private readonly string _isoPath;

        private ComboBox _cmbResolution;
        private RadioButton _rbFullscreen;
        private RadioButton _rbWindowed;
        private CheckBox _chkReshade;
        private Label _lblStatus;
        private Label _lblReshadeHint;
        private Button _btnPlay;
        private Button _btnApply;
        private Button _btnSaves;
        private Button _btnPatch;
        private Button _btnUpdate;
        private Button _btnHelp;
        private Image _bannerImage;
        private bool _settingsDirty;
        private bool _loadingUi;

        // Только 100% проверенные широкоформатные пресеты без поломки карты мира и STATUS.dll!
        private readonly Tuple<string, int, int>[] _resolutions = new[]
        {
            Tuple.Create("1600 x 900  (16:9 HD+ — Рекомендуется)", 1600, 900),
            Tuple.Create("1280 x 720  (16:9 — Крупный интерфейс)", 1280, 720),
        };

        public LauncherForm()
        {
            _rootDir = (Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? AppDomain.CurrentDomain.BaseDirectory).TrimEnd('\\');
            _gameDir = ResolveGameDir(_rootDir);
            _isoPath = ResolveIsoPath(_rootDir);

            Text = "Корсары II: Золотой Предел — Лаунчер " + CurrentVersion;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(760, 520);
            BackColor = BgDark;
            ForeColor = TextLight;
            Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);
            AutoScaleMode = AutoScaleMode.None;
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
                Size = new Size(760, 210),
                BackColor = Color.FromArgb(14, 24, 40),
            };
            header.Paint += (s, e) =>
            {
                Graphics g = e.Graphics;
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
                if (_bannerImage != null)
                    g.DrawImage(_bannerImage, new Rectangle(0, 0, header.Width, header.Height));
                else
                    using (var br = new LinearGradientBrush(header.ClientRectangle, Color.FromArgb(18, 44, 72), BgDark, 90f))
                        g.FillRectangle(br, header.ClientRectangle);

                using (var pen = new Pen(BorderGold, 2f))
                    g.DrawLine(pen, 0, header.Height - 1, header.Width, header.Height - 1);

                using (var fTitle = new Font("Georgia", 24f, FontStyle.Bold))
                using (var fSub = new Font("Segoe UI", 10.5f, FontStyle.Regular))
                using (var bShadow = new SolidBrush(Color.FromArgb(200, 0, 0, 0)))
                using (var bGold = new SolidBrush(AccentGold))
                using (var bSub = new SolidBrush(TextLight))
                {
                    g.DrawString("КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ", fTitle, bShadow, 26, 126);
                    g.DrawString("КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ", fTitle, bGold, 24, 124);
                    g.DrawString("Definitive Edition " + CurrentVersion + "  •  Storm 1.0 HD Remaster  •  26 островов  •  100% русская озвучка",
                        fSub, bShadow, 27, 171);
                    g.DrawString("Definitive Edition " + CurrentVersion + "  •  Storm 1.0 HD Remaster  •  26 островов  •  100% русская озвучка",
                        fSub, bSub, 26, 170);
                }
            };
            Controls.Add(header);

            var leftCard = CreateCard(new Point(22, 228), new Size(370, 236), "ГРАФИКА, ЭКРАН И RESHADE");
            Controls.Add(leftCard);

            var lblRes = new Label
            {
                Text = "Разрешение экрана (3D-рендер: max + 8x MSAA):",
                Location = new Point(16, 36),
                Size = new Size(342, 20),
                ForeColor = TextMuted,
            };
            leftCard.Controls.Add(lblRes);

            _cmbResolution = new ComboBox
            {
                Location = new Point(16, 60),
                Size = new Size(338, 26),
                DropDownStyle = ComboBoxStyle.DropDownList,
                BackColor = BtnDark,
                ForeColor = TextLight,
                FlatStyle = FlatStyle.Flat,
            };
            foreach (var r in _resolutions) _cmbResolution.Items.Add(r.Item1);
            _cmbResolution.SelectedIndex = 0;
            _cmbResolution.SelectedIndexChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_cmbResolution);

            _rbFullscreen = new RadioButton
            {
                Text = "Полноэкранный (без рамок)",
                Location = new Point(16, 98),
                Size = new Size(205, 22),
                ForeColor = TextLight,
                Checked = true,
            };
            _rbWindowed = new RadioButton
            {
                Text = "Оконный режим",
                Location = new Point(224, 98),
                Size = new Size(134, 22),
                ForeColor = TextLight,
            };
            _rbFullscreen.CheckedChanged += MarkSettingsDirty;
            _rbWindowed.CheckedChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_rbFullscreen);
            leftCard.Controls.Add(_rbWindowed);

            _chkReshade = new CheckBox
            {
                Text = "Включить ReShade 6.8 (Bloom, CAS, цветокоррекция)",
                Location = new Point(16, 132),
                Size = new Size(340, 24),
                ForeColor = AccentGold,
                Checked = true,
            };
            _chkReshade.CheckedChanged += MarkSettingsDirty;
            leftCard.Controls.Add(_chkReshade);

            _lblReshadeHint = new Label
            {
                Text = "В игре шейдеры также можно вкл/выкл клавишей ScrollLock.",
                Location = new Point(16, 158),
                Size = new Size(338, 20),
                ForeColor = TextMuted,
                Font = new Font("Segoe UI", 8.5f),
            };
            leftCard.Controls.Add(_lblReshadeHint);

            _btnApply = CreateActionButton("Сохранить настройки", new Point(16, 188), new Size(338, 34), false);
            _btnApply.Click += OnApplySettings;
            leftCard.Controls.Add(_btnApply);

            var rightCard = CreateCard(new Point(408, 228), new Size(330, 236), "ЗАПУСК И ОБСЛУЖИВАНИЕ");
            Controls.Add(rightCard);

            _btnPlay = CreateActionButton("▶   ИГРАТЬ В ЗОЛОТОЙ ПРЕДЕЛ", new Point(16, 38), new Size(298, 52), true);
            _btnPlay.Font = new Font("Segoe UI", 11.5f, FontStyle.Bold);
            _btnPlay.Click += OnPlayClicked;
            rightCard.Controls.Add(_btnPlay);

            _btnSaves = CreateActionButton("Папка сохранений (SAVES)", new Point(16, 102), new Size(298, 34), false);
            _btnSaves.Click += OnOpenSaves;
            rightCard.Controls.Add(_btnSaves);

            _btnPatch = CreateActionButton("Применить патч (.zip)", new Point(16, 144), new Size(144, 34), false);
            _btnPatch.Click += OnApplyPatch;
            rightCard.Controls.Add(_btnPatch);

            _btnUpdate = CreateActionButton("Обновления", new Point(170, 144), new Size(144, 34), false);
            _btnUpdate.Click += OnCheckUpdates;
            rightCard.Controls.Add(_btnUpdate);

            _btnHelp = CreateActionButton("Управление (WASD) и подсказки", new Point(16, 188), new Size(298, 34), false);
            _btnHelp.Click += OnShowHelp;
            rightCard.Controls.Add(_btnHelp);

            _lblStatus = new Label
            {
                Location = new Point(22, 476),
                Size = new Size(716, 30),
                ForeColor = TextMuted,
                Font = new Font("Segoe UI", 9f),
                TextAlign = ContentAlignment.MiddleLeft,
            };
            Controls.Add(_lblStatus);
        }

        private void MarkSettingsDirty(object sender, EventArgs e)
        {
            if (!_loadingUi) _settingsDirty = true;
        }

        private static Panel CreateCard(Point loc, Size size, string title)
        {
            var p = new Panel { Location = loc, Size = size, BackColor = PanelDark };
            p.Paint += (s, e) =>
            {
                using (var pen = new Pen(Color.FromArgb(95, BorderGold), 1f))
                    e.Graphics.DrawRectangle(pen, 0, 0, p.Width - 1, p.Height - 1);
                using (var f = new Font("Segoe UI", 8.5f, FontStyle.Bold))
                using (var br = new SolidBrush(AccentGold))
                    e.Graphics.DrawString(title, f, br, 15, 10);
                using (var pen2 = new Pen(Color.FromArgb(60, BorderGold), 1f))
                    e.Graphics.DrawLine(pen2, 14, 29, p.Width - 14, 29);
            };
            return p;
        }

        private static Button CreateActionButton(string text, Point loc, Size size, bool primary)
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
                    int idx = Array.FindIndex(_resolutions, r => r.Item2 == w && r.Item3 == h);
                    _cmbResolution.SelectedIndex = idx >= 0 ? idx : 0;
                }

                string dgPath = Path.Combine(_gameDir, "dgVoodoo.conf");
                if (File.Exists(dgPath))
                {
                    string dg = ReadLatin1(dgPath);
                    var m = Regex.Match(dg, @"(?mi)^[ \t]*FullScreenMode[ \t]*=[ \t]*(\S+)");
                    bool fs = !m.Success || !string.Equals(m.Groups[1].Value, "false", StringComparison.OrdinalIgnoreCase);
                    _rbFullscreen.Checked = fs;
                    _rbWindowed.Checked = !fs;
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

                    var res = _resolutions[Math.Max(0, _cmbResolution.SelectedIndex)];
                    bool fs = _rbFullscreen.Checked;
                    string modeStr = fs ? "true" : "false";
                    string attrs = fs ? "fake" : "";

                    string iniPath = Path.Combine(_gameDir, "engine.ini");
                    string dgPath = Path.Combine(_gameDir, "dgVoodoo.conf");
                    if (!File.Exists(iniPath) || !File.Exists(dgPath))
                        throw new FileNotFoundException("Отсутствует engine.ini или dgVoodoo.conf в папке Game.");

                    string ini = ReadLatin1(iniPath);
                    ini = ReplaceIniKeyStrict(ini, "WINDOW_WIDTH", res.Item2.ToString(), @"[ \t]+");
                    ini = ReplaceIniKeyStrict(ini, "WINDOW_HEIGHT", res.Item3.ToString(), @"[ \t]+");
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
                    dg = ReplaceIniKeyStrict(dg, "Resolution", "max", @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "Antialiasing", "8x", @"[ \t]*=[ \t]*");
                    dg = ReplaceIniKeyStrict(dg, "FPSLimit", "60", @"[ \t]*=[ \t]*");

                    WriteTwoConfigsTransactional(iniPath, dgPath, ini, dg);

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
                    string msg = string.Format("Сохранено: {0}x{1}, {2}, ReShade: {3}.",
                        res.Item2, res.Item3, fs ? "полный экран" : "окно", _chkReshade.Checked ? "Вкл" : "Выкл");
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
                Process.Start(psi);
                SetStatus("Игра запущена! Приятного плавания по Золотому Пределу.");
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

        private static bool IsPathInsideDir(string fullPath, string fullBaseDir)
        {
            string prefix = fullBaseDir.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar;
            return fullPath.StartsWith(prefix, StringComparison.OrdinalIgnoreCase);
        }

        private static Tuple<int, bool> ExtractPatchZipTransactional(string zipPath, string gameDir, string rootDir)
        {
            string fullGame = Path.GetFullPath(gameDir);
            string fullRoot = Path.GetFullPath(rootDir);
            string selfExe = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);

            // Фаза 1: полная предпроверка всех записей архива (Zip Slip, лимит размера, белый список)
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

                // Фаза 2: транзакционная распаковка с резервным копированием и откатом при любом сбое
                string backupDir = Path.Combine(Path.GetTempPath(), "gr_patch_bak_" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(backupDir);
                var backups = new List<Tuple<string, string, bool>>(); // (dest, backupPathOrNull, wasSelfRenamed)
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

        private static Version ParseSemver(string tag)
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
                    req.UserAgent = "CorsairsGoldenReachLauncher/4.0.1";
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
                "УПРАВЛЕНИЕ (СОВРЕМЕННАЯ РАСКЛАДКА WASD):\n" +
                "  W / A / S / D     — ходьба на суше / паруса и штурвал в море\n" +
                "  Shift             — бег по городу\n" +
                "  E или Пробел      — разговор, вход в здания, выход к пирсу, залп из пушек\n" +
                "  Enter (в море)    — меню команд (выход на Глобальную карту 26 островов)\n" +
                "  Q / V             — камера от 1-го лица на суше (в городе)\n" +
                "  Tab / C           — переключение камеры в море (3-е / 1-е лицо)\n" +
                "  F1                — меню, судовой журнал, карта, навыки и сохранения\n" +
                "  F3 или F5         — быстрое сохранение\n" +
                "  F7 или F9         — быстрая загрузка\n" +
                "  ScrollLock        — мгновенно вкл/выкл шейдеры ReShade 6.8\n\n" +
                "ПОЛЕЗНЫЙ СОВЕТ:\n" +
                "  Для чёткого интерфейса и стабильной Глобальной карты используйте режим\n" +
                "  1600x900 — при этом 3D-графика автоматически рендерится в максимальном\n" +
                "  разрешении вашего монитора (Full HD / 2K) со сглаживанием 8x MSAA!";
            MessageBox.Show(help, "Управление — Корсары II: Золотой Предел", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
    }
}
