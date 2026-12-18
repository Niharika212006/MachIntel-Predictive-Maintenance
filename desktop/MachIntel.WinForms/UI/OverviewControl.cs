using System.Diagnostics;
using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;

namespace MachIntel.WinForms.UI;

public sealed class OverviewControl : UserControl
{
    private readonly MachIntelApiClient _apiClient;
    private readonly Label _lblStatusBanner;
    private readonly Label _lblTotalObs;
    private readonly Label _lblEquipmentCount;
    private readonly Label _lblLowRisk;
    private readonly Label _lblHighRisk;
    private readonly Label _lblCriticalAlerts;
    private readonly Label _lblApiStatus;
    private readonly Label _lblModelAvailability;
    private readonly Label _lblLastAnalysis;
    private readonly DataGridView _alertsGrid;
    private readonly Button _btnRefresh;
    private readonly Button _btnOpenDashboard;
    private CancellationTokenSource? _cts;

    public OverviewControl(MachIntelApiClient apiClient)
    {
        _apiClient = apiClient;
        BackColor = ThemePalette.Background;
        Dock = DockStyle.Fill;
        Padding = new Padding(16);

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            RowCount = 4,
            ColumnCount = 1,
            BackColor = ThemePalette.Background
        };
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 48));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 36));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 210));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));

        // Top toolbar
        var headerPanel = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight,
            WrapContents = false
        };
        var lblTitle = new Label
        {
            Text = "System Overview",
            Font = ThemePalette.HeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            AutoSize = true,
            Margin = new Padding(0, 6, 18, 0)
        };
        _btnRefresh = ThemePalette.CreateActionButton("Refresh Overview", Color.FromArgb(2, 132, 199));
        _btnRefresh.Margin = new Padding(0, 2, 8, 0);
        _btnRefresh.Click += async (_, _) => await RefreshAsync();

        _btnOpenDashboard = ThemePalette.CreateActionButton("Open Web Dashboard", Color.FromArgb(51, 65, 85));
        _btnOpenDashboard.Margin = new Padding(0, 2, 0, 0);
        _btnOpenDashboard.Click += (_, _) => OpenWebDashboard();

        headerPanel.Controls.AddRange(new Control[] { lblTitle, _btnRefresh, _btnOpenDashboard });

        _lblStatusBanner = new Label
        {
            Dock = DockStyle.Fill,
            Text = "Ready. Click Refresh Overview to query backend metrics.",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            TextAlign = ContentAlignment.MiddleLeft
        };

        // KPI Grid (2 rows x 4 cols)
        var kpiGrid = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            ColumnCount = 4,
            RowCount = 2,
            Margin = new Padding(0, 6, 0, 10)
        };
        for (int c = 0; c < 4; c++) kpiGrid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 25F));
        kpiGrid.RowStyles.Add(new RowStyle(SizeType.Percent, 50F));
        kpiGrid.RowStyles.Add(new RowStyle(SizeType.Percent, 50F));

        _lblTotalObs = CreateKpiCard(kpiGrid, 0, 0, "Total Analysed Observations", "0", ThemePalette.AccentBlue);
        _lblEquipmentCount = CreateKpiCard(kpiGrid, 1, 0, "Registered Equipment", "0", ThemePalette.TextPrimary);
        _lblLowRisk = CreateKpiCard(kpiGrid, 2, 0, "Low-Risk Observations", "0", ThemePalette.RiskLow);
        _lblHighRisk = CreateKpiCard(kpiGrid, 3, 0, "High-Risk Observations", "0", ThemePalette.RiskHigh);

        _lblCriticalAlerts = CreateKpiCard(kpiGrid, 0, 1, "Critical Risk Records", "0", ThemePalette.RiskCritical);
        _lblApiStatus = CreateKpiCard(kpiGrid, 1, 1, "API Connection Status", "Unknown", ThemePalette.TextMuted);
        _lblModelAvailability = CreateKpiCard(kpiGrid, 2, 1, "ML Model Availability", "Unknown", ThemePalette.TextMuted);
        _lblLastAnalysis = CreateKpiCard(kpiGrid, 3, 1, "Last Analysis Timestamp", "None", ThemePalette.TextMuted);

        // Recent Alerts Panel
        var alertsContainer = new Panel { Dock = DockStyle.Fill };
        var lblAlerts = new Label
        {
            Text = "Recent High & Critical Alerts",
            Font = ThemePalette.SubHeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            UseMnemonic = false,
            Dock = DockStyle.Top,
            Height = 28
        };
        _alertsGrid = new DataGridView { Dock = DockStyle.Fill };
        ThemePalette.StyleDataGrid(_alertsGrid);
        _alertsGrid.Columns.Add("Severity", "Severity");
        _alertsGrid.Columns.Add("EquipmentId", "Equipment");
        _alertsGrid.Columns.Add("Title", "Alert Title");
        _alertsGrid.Columns.Add("Message", "Details");
        _alertsGrid.Columns.Add("CreatedAt", "Timestamp (Local)");
        _alertsGrid.Columns["Severity"]!.FillWeight = 12;
        _alertsGrid.Columns["EquipmentId"]!.FillWeight = 15;
        _alertsGrid.Columns["Title"]!.FillWeight = 28;
        _alertsGrid.Columns["Message"]!.FillWeight = 30;
        _alertsGrid.Columns["CreatedAt"]!.FillWeight = 15;

        alertsContainer.Controls.Add(_alertsGrid);
        alertsContainer.Controls.Add(lblAlerts);

        root.Controls.Add(headerPanel, 0, 0);
        root.Controls.Add(_lblStatusBanner, 0, 1);
        root.Controls.Add(kpiGrid, 0, 2);
        root.Controls.Add(alertsContainer, 0, 3);
        Controls.Add(root);
    }

    private static Label CreateKpiCard(TableLayoutPanel parent, int col, int row, string title, string initialValue, Color accent)
    {
        var card = new Panel
        {
            Dock = DockStyle.Fill,
            BackColor = ThemePalette.Surface,
            Margin = new Padding(4),
            Padding = new Padding(10, 8, 10, 8)
        };
        card.Paint += (_, e) =>
        {
            using var pen = new Pen(ThemePalette.Border, 1);
            e.Graphics.DrawRectangle(pen, 0, 0, card.Width - 1, card.Height - 1);
        };

        var lblTitle = new Label
        {
            Text = title,
            ForeColor = ThemePalette.TextMuted,
            Font = new Font("Segoe UI", 8.5F, FontStyle.Regular),
            Dock = DockStyle.Top,
            Height = 20
        };
        var lblVal = new Label
        {
            Text = initialValue,
            ForeColor = accent,
            Font = new Font("Segoe UI", 11.5F, FontStyle.Bold),
            Dock = DockStyle.Fill,
            AutoEllipsis = true,
            TextAlign = ContentAlignment.MiddleLeft
        };
        card.Controls.Add(lblVal);
        card.Controls.Add(lblTitle);
        parent.Controls.Add(card, col, row);
        return lblVal;
    }

    public async Task RefreshAsync()
    {
        _cts?.Cancel();
        _cts = new CancellationTokenSource();
        var ct = _cts.Token;

        _btnRefresh.Enabled = false;
        _lblStatusBanner.Text = "Loading operational summary from backend...";
        _lblStatusBanner.ForeColor = ThemePalette.AccentBlue;

        try
        {
            HealthResponse health = await _apiClient.GetHealthAsync(ct);
            DashboardSummaryResponse summary = await _apiClient.GetDashboardSummaryAsync(ct);
            List<AlertItemResponse> alerts = await _apiClient.GetAlertsAsync(25, ct);

            _lblTotalObs.Text = $"{summary.TotalObservations} (Sim: {summary.SimulatedObservations})";
            _lblEquipmentCount.Text = summary.RegisteredEquipmentCount.ToString();
            _lblLowRisk.Text = summary.LowRiskCount.ToString();
            _lblHighRisk.Text = summary.HighRiskCount.ToString();
            _lblCriticalAlerts.Text = summary.CriticalAlertCount.ToString();

            _lblApiStatus.Text = health.Status.Equals("ok", StringComparison.OrdinalIgnoreCase)
                ? "Connected"
                : "Degraded";
            _lblApiStatus.ForeColor = health.Status.Equals("ok", StringComparison.OrdinalIgnoreCase)
                ? ThemePalette.RiskLow
                : ThemePalette.RiskModerate;

            _lblModelAvailability.Text = summary.ModelAvailable
                ? $"Ready ({summary.ModelVersion})"
                : "Unavailable";
            _lblModelAvailability.ForeColor = summary.ModelAvailable
                ? ThemePalette.RiskLow
                : ThemePalette.RiskCritical;

            _lblLastAnalysis.Text = summary.LastAnalysisTimestamp.HasValue
                ? summary.LastAnalysisTimestamp.Value.ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss")
                : "No analyses yet";
            _lblLastAnalysis.ForeColor = ThemePalette.TextPrimary;

            _alertsGrid.Rows.Clear();
            foreach (AlertItemResponse alert in alerts)
            {
                int rowIdx = _alertsGrid.Rows.Add(
                    alert.Severity,
                    alert.EquipmentId ?? "UNASSIGNED",
                    alert.Title,
                    alert.Message,
                    alert.CreatedAt.ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss"));
                _alertsGrid.Rows[rowIdx].Cells["Severity"].Style.ForeColor = ThemePalette.GetRiskColor(alert.Severity);
            }

            _lblStatusBanner.Text = summary.TotalObservations == 0
                ? "Connected. No observations stored yet - import a CSV or run an individual analysis."
                : $"Updated {DateTime.Now:HH:mm:ss} | Avg. health score: {summary.AverageHealthIndicator?.ToString("F1") ?? "N/A"}%";
            _lblStatusBanner.ForeColor = ThemePalette.RiskLow;
        }
        catch (OperationCanceledException)
        {
            // Superseded by newer refresh
        }
        catch (Exception ex)
        {
            _lblApiStatus.Text = "Disconnected";
            _lblApiStatus.ForeColor = ThemePalette.RiskCritical;
            _lblModelAvailability.Text = "Unknown";
            _lblModelAvailability.ForeColor = ThemePalette.TextMuted;
            _lblStatusBanner.Text = $"Backend unavailable: {ex.Message}";
            _lblStatusBanner.ForeColor = ThemePalette.RiskCritical;
        }
        finally
        {
            _btnRefresh.Enabled = true;
        }
    }

    private void OpenWebDashboard()
    {
        try
        {
            Process.Start(new ProcessStartInfo
            {
                FileName = _apiClient.BaseUrl + "/",
                UseShellExecute = true
            });
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, $"Could not launch browser: {ex.Message}", "MachIntel", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }
}
