using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;
using MachIntel.WinForms.UI;

namespace MachIntel.WinForms;

public sealed class MainForm : Form
{
    private readonly AppSettings _settings;
    private readonly MachIntelApiClient _apiClient;
    private readonly TabControl _tabs;
    private readonly OverviewControl _overviewControl;
    private readonly CsvImportControl _csvImportControl;
    private readonly SingleAnalysisControl _singleAnalysisControl;
    private readonly PredictionHistoryControl _historyControl;
    private readonly SettingsControl _settingsControl;
    private readonly StatusStrip _statusStrip;
    private readonly ToolStripStatusLabel _statusLabel;

    public MainForm()
    {
        _settings = SettingsService.Load();
        _apiClient = new MachIntelApiClient(_settings.BackendBaseUrl, timeoutSeconds: _settings.RequestTimeoutSeconds);

        Text = "MachIntel - Predictive Maintenance & Equipment Health Monitor";
        Size = new Size(1320, 820);
        MinimumSize = new Size(1024, 680);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = ThemePalette.Background;
        ForeColor = ThemePalette.TextPrimary;

        // Top Header Bar
        var topBanner = new TableLayoutPanel
        {
            Dock = DockStyle.Top,
            Height = 48,
            ColumnCount = 2,
            RowCount = 1,
            BackColor = ThemePalette.SurfaceAlt,
            Padding = new Padding(14, 6, 14, 6)
        };
        topBanner.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 58));
        topBanner.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 42));
        var lblBrand = new Label
        {
            Text = "MACHINTEL  |  Industrial Equipment Health & Predictive Maintenance",
            Font = new Font("Segoe UI", 11.5F, FontStyle.Bold),
            ForeColor = ThemePalette.AccentBlue,
            Dock = DockStyle.Fill,
            UseMnemonic = false,
            AutoEllipsis = true,
            TextAlign = ContentAlignment.MiddleLeft
        };
        var lblDisclaimer = new Label
        {
            Text = "UCI AI4I 2020 Benchmark · Local Monitoring Tool",
            Font = new Font("Segoe UI", 8.5F, FontStyle.Italic),
            ForeColor = ThemePalette.TextMuted,
            Dock = DockStyle.Fill,
            UseMnemonic = false,
            AutoEllipsis = true,
            TextAlign = ContentAlignment.MiddleRight
        };
        topBanner.Controls.Add(lblBrand, 0, 0);
        topBanner.Controls.Add(lblDisclaimer, 1, 0);

        _tabs = new TabControl
        {
            Dock = DockStyle.Fill,
            Font = new Font("Segoe UI", 10F, FontStyle.Regular)
        };

        _overviewControl = new OverviewControl(_apiClient);
        _csvImportControl = new CsvImportControl(_apiClient, OnDataMutated);
        _singleAnalysisControl = new SingleAnalysisControl(_apiClient, OnDataMutated);
        _historyControl = new PredictionHistoryControl(_apiClient);
        _settingsControl = new SettingsControl(_apiClient, _settings, OnDataMutated);

        _tabs.TabPages.Add(CreateTab("Overview", _overviewControl));
        _tabs.TabPages.Add(CreateTab("CSV Import", _csvImportControl));
        _tabs.TabPages.Add(CreateTab("Individual Analysis", _singleAnalysisControl));
        _tabs.TabPages.Add(CreateTab("Prediction History", _historyControl));
        _tabs.TabPages.Add(CreateTab("Settings & Diagnostics", _settingsControl));

        _tabs.SelectedIndexChanged += async (_, _) =>
        {
            if (_tabs.SelectedIndex == 0) await _overviewControl.RefreshAsync();
            else if (_tabs.SelectedIndex == 3) await _historyControl.LoadHistoryAsync();
        };

        _statusStrip = new StatusStrip
        {
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextMuted
        };
        _statusLabel = new ToolStripStatusLabel($"Backend Endpoint: {_apiClient.BaseUrl}");
        _statusStrip.Items.Add(_statusLabel);

        Controls.Add(_tabs);
        Controls.Add(topBanner);
        Controls.Add(_statusStrip);

        Shown += async (_, _) => await _overviewControl.RefreshAsync();
        FormClosed += (_, _) => _apiClient.Dispose();
    }

    private static TabPage CreateTab(string title, Control content)
    {
        var page = new TabPage(title)
        {
            BackColor = ThemePalette.Background,
            ForeColor = ThemePalette.TextPrimary
        };
        page.Controls.Add(content);
        return page;
    }

    private void OnDataMutated()
    {
        _statusLabel.Text = $"Backend Endpoint: {_apiClient.BaseUrl} | Updated at {DateTime.Now:HH:mm:ss}";
    }
}
