using System.Diagnostics;
using System.Reflection;
using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;

namespace MachIntel.WinForms.UI;

public sealed class SettingsControl : UserControl
{
    private readonly MachIntelApiClient _apiClient;
    private readonly AppSettings _settings;
    private readonly Action _onSettingsUpdated;
    private readonly TextBox _txtApiUrl;
    private readonly Button _btnSaveAndTest;
    private readonly Label _lblConnectionResult;
    private readonly TextBox _txtDiagnostics;

    public SettingsControl(MachIntelApiClient apiClient, AppSettings settings, Action onSettingsUpdated)
    {
        _apiClient = apiClient;
        _settings = settings;
        _onSettingsUpdated = onSettingsUpdated;

        BackColor = ThemePalette.Background;
        Dock = DockStyle.Fill;
        Padding = new Padding(20);

        var root = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 3, ColumnCount = 1 };
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 145));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 36));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));

        var card = new Panel { Dock = DockStyle.Fill, BackColor = ThemePalette.Surface, Padding = new Padding(16) };
        var lblHeader = new Label
        {
            Text = "Application Settings & Diagnostics",
            Font = ThemePalette.HeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            Dock = DockStyle.Top,
            Height = 32
        };

        var urlRow = new FlowLayoutPanel { Dock = DockStyle.Top, Height = 44, Padding = new Padding(0, 8, 0, 0) };
        var lblUrl = new Label
        {
            Text = "Backend API URL:",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            AutoSize = true,
            Margin = new Padding(0, 8, 8, 0)
        };
        _txtApiUrl = new TextBox
        {
            Text = _settings.BackendBaseUrl,
            Width = 320,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            BorderStyle = BorderStyle.FixedSingle,
            Font = ThemePalette.BodyFont,
            Margin = new Padding(0, 5, 10, 0)
        };
        _btnSaveAndTest = ThemePalette.CreateActionButton("Save & Test Connection", Color.FromArgb(2, 132, 199));
        _btnSaveAndTest.Click += async (_, _) => await SaveAndTestAsync();
        urlRow.Controls.AddRange(new Control[] { lblUrl, _txtApiUrl, _btnSaveAndTest });

        string appVer = Assembly.GetExecutingAssembly().GetName().Version?.ToString() ?? "1.0.0";
        var lblVersion = new Label
        {
            Text = $"Desktop Application Version: {appVer} (.NET 10 Windows Forms) | Config Path: %LocalAppData%\\MachIntel\\desktop_settings.json",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            Dock = DockStyle.Bottom,
            Height = 24
        };

        card.Controls.Add(lblVersion);
        card.Controls.Add(urlRow);
        card.Controls.Add(lblHeader);

        _lblConnectionResult = new Label
        {
            Dock = DockStyle.Fill,
            Text = "Click 'Save & Test Connection' to verify backend API and ML model metadata.",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            TextAlign = ContentAlignment.MiddleLeft
        };

        _txtDiagnostics = new TextBox
        {
            Dock = DockStyle.Fill,
            Multiline = true,
            ReadOnly = true,
            ScrollBars = ScrollBars.Vertical,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            BorderStyle = BorderStyle.FixedSingle,
            Font = new Font("Consolas", 9.5F)
        };

        root.Controls.Add(card, 0, 0);
        root.Controls.Add(_lblConnectionResult, 0, 1);
        root.Controls.Add(_txtDiagnostics, 0, 2);
        Controls.Add(root);
    }

    public async Task SaveAndTestAsync()
    {
        string url = _txtApiUrl.Text.Trim();
        if (!Uri.TryCreate(url, UriKind.Absolute, out Uri? parsed) || (parsed.Scheme != "http" && parsed.Scheme != "https"))
        {
            _lblConnectionResult.Text = "Invalid URL. Enter a valid http:// or https:// address (e.g., http://127.0.0.1:8000).";
            _lblConnectionResult.ForeColor = ThemePalette.RiskCritical;
            return;
        }

        _settings.BackendBaseUrl = url.TrimEnd('/');
        SettingsService.Save(_settings);
        _apiClient.UpdateBaseUrl(_settings.BackendBaseUrl);

        _btnSaveAndTest.Enabled = false;
        _lblConnectionResult.Text = $"Testing connection to {_apiClient.BaseUrl}...";
        _lblConnectionResult.ForeColor = ThemePalette.AccentBlue;

        var sw = Stopwatch.StartNew();
        try
        {
            HealthResponse health = await _apiClient.GetHealthAsync();
            sw.Stop();
            ModelInfoResponse? info = health.ModelAvailable ? await _apiClient.GetModelInfoAsync() : null;

            _lblConnectionResult.Text = $"Connected to {health.Service} v{health.Version} in {sw.ElapsedMilliseconds} ms.";
            _lblConnectionResult.ForeColor = ThemePalette.RiskLow;

            _txtDiagnostics.Text =
                $"API Base URL       : {_apiClient.BaseUrl}\r\n" +
                $"Health Status      : {health.Status} (Latency: {sw.ElapsedMilliseconds} ms)\r\n" +
                $"Database Connected : {health.DatabaseConnected}\r\n" +
                $"Model Available    : {health.ModelAvailable}\r\n" +
                $"Model Version      : {health.ModelVersion}\r\n" +
                $"Model Family       : {info?.SelectedModelFamily ?? "Unavailable"}\r\n" +
                $"Calibration        : {info?.Calibration ?? "N/A"}\r\n" +
                $"Decision Threshold : {info?.Threshold.ToString("F4") ?? "N/A"}\r\n" +
                $"Trained At (UTC)   : {info?.TrainedAtUtc ?? "N/A"}\r\n" +
                $"Note               : {info?.CalibrationNote ?? "Start the FastAPI backend via scripts/start_backend.ps1 if offline."}";

            _onSettingsUpdated();
        }
        catch (Exception ex)
        {
            sw.Stop();
            _lblConnectionResult.Text = $"Connection test failed: {ex.Message}";
            _lblConnectionResult.ForeColor = ThemePalette.RiskCritical;
            _txtDiagnostics.Text =
                $"Target URL : {_apiClient.BaseUrl}\r\n" +
                $"Error      : {ex.Message}\r\n\r\n" +
                "Troubleshooting Steps:\r\n" +
                "1. Ensure the FastAPI backend is running on localhost (scripts\\start_backend.ps1).\r\n" +
                "2. Verify port 8000 is not blocked or in use by another process.\r\n" +
                "3. Check that ml\\artifacts\\machintel_model_v1.joblib exists.";
        }
        finally
        {
            _btnSaveAndTest.Enabled = true;
        }
    }
}
