using System.Text;
using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;

namespace MachIntel.WinForms.UI;

public sealed class PredictionHistoryControl : UserControl
{
    private readonly MachIntelApiClient _apiClient;
    private readonly TextBox _txtSearch;
    private readonly ComboBox _cboRiskFilter;
    private readonly CheckBox _chkDateFilter;
    private readonly DateTimePicker _dtFrom;
    private readonly DateTimePicker _dtTo;
    private readonly ComboBox _cboSortBy;
    private readonly ComboBox _cboSortDir;
    private readonly Button _btnApply;
    private readonly Button _btnExportCsv;
    private readonly Label _lblStatus;
    private readonly DataGridView _historyGrid;
    private readonly TextBox _txtDetails;

    private List<PredictionResultResponse> _loadedItems = new();

    public PredictionHistoryControl(MachIntelApiClient apiClient)
    {
        _apiClient = apiClient;
        BackColor = ThemePalette.Background;
        Dock = DockStyle.Fill;
        Padding = new Padding(16);

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            RowCount = 4,
            ColumnCount = 1
        };
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 52));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 28));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 65));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 35));

        var filterBar = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight,
            WrapContents = true
        };

        _txtSearch = new TextBox
        {
            Width = 170,
            PlaceholderText = "Search equipment/type...",
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            BorderStyle = BorderStyle.FixedSingle,
            Font = ThemePalette.BodyFont,
            Margin = new Padding(0, 6, 8, 4)
        };

        _cboRiskFilter = new ComboBox
        {
            Width = 110,
            DropDownStyle = ComboBoxStyle.DropDownList,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            Margin = new Padding(0, 5, 8, 4)
        };
        _cboRiskFilter.Items.AddRange(new object[] { "All", "Low", "Moderate", "High", "Critical" });
        _cboRiskFilter.SelectedIndex = 0;

        _chkDateFilter = new CheckBox
        {
            Text = "Date Range:",
            ForeColor = ThemePalette.TextMuted,
            AutoSize = true,
            Margin = new Padding(4, 8, 4, 4)
        };
        _dtFrom = new DateTimePicker { Format = DateTimePickerFormat.Short, Width = 105, Value = DateTime.Today.AddDays(-7), Enabled = false, Margin = new Padding(2, 5, 4, 4) };
        _dtTo = new DateTimePicker { Format = DateTimePickerFormat.Short, Width = 105, Value = DateTime.Today.AddDays(1), Enabled = false, Margin = new Padding(2, 5, 8, 4) };
        _chkDateFilter.CheckedChanged += (_, _) =>
        {
            _dtFrom.Enabled = _chkDateFilter.Checked;
            _dtTo.Enabled = _chkDateFilter.Checked;
        };

        _cboSortBy = new ComboBox
        {
            Width = 130,
            DropDownStyle = ComboBoxStyle.DropDownList,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            Margin = new Padding(0, 5, 6, 4)
        };
        _cboSortBy.Items.AddRange(new object[] { "created_at", "risk_score", "priority_score", "health_indicator" });
        _cboSortBy.SelectedIndex = 0;

        _cboSortDir = new ComboBox
        {
            Width = 80,
            DropDownStyle = ComboBoxStyle.DropDownList,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            Margin = new Padding(0, 5, 8, 4)
        };
        _cboSortDir.Items.AddRange(new object[] { "desc", "asc" });
        _cboSortDir.SelectedIndex = 0;

        _btnApply = ThemePalette.CreateActionButton("Search / Filter", Color.FromArgb(2, 132, 199));
        _btnApply.Click += async (_, _) => await LoadHistoryAsync();

        _btnExportCsv = ThemePalette.CreateActionButton("Export CSV", Color.FromArgb(22, 163, 74));
        _btnExportCsv.Click += (_, _) => ExportLoadedToCsv();

        filterBar.Controls.AddRange(new Control[]
        {
            _txtSearch, _cboRiskFilter, _chkDateFilter, _dtFrom, _dtTo, _cboSortBy, _cboSortDir, _btnApply, _btnExportCsv
        });

        _lblStatus = new Label
        {
            Dock = DockStyle.Fill,
            Text = "Ready. Click Search / Filter to view persisted predictions.",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            TextAlign = ContentAlignment.MiddleLeft
        };

        _historyGrid = new DataGridView { Dock = DockStyle.Fill };
        ThemePalette.StyleDataGrid(_historyGrid);
        _historyGrid.Columns.Add("Id", "ID");
        _historyGrid.Columns.Add("Timestamp", "Timestamp (Local)");
        _historyGrid.Columns.Add("Equipment", "Equipment ID");
        _historyGrid.Columns.Add("Source", "Source");
        _historyGrid.Columns.Add("RiskCategory", "Risk Category");
        _historyGrid.Columns.Add("RiskScore", "Risk Score");
        _historyGrid.Columns.Add("Health", "Est. Health %");
        _historyGrid.Columns.Add("Priority", "Priority");
        _historyGrid.Columns["Id"]!.FillWeight = 7;
        _historyGrid.Columns["Timestamp"]!.FillWeight = 20;
        _historyGrid.Columns["Source"]!.FillWeight = 13;
        _historyGrid.Columns["RiskCategory"]!.FillWeight = 13;
        _historyGrid.SelectionChanged += (_, _) => ShowSelectedDetails();

        var detailPanel = new Panel { Dock = DockStyle.Fill, Padding = new Padding(0, 8, 0, 0) };
        var lblDetail = new Label
        {
            Text = "Selected Prediction Inspection & Sensor Breakdown",
            Font = ThemePalette.SubHeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            Dock = DockStyle.Top,
            Height = 24
        };
        _txtDetails = new TextBox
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
        detailPanel.Controls.Add(_txtDetails);
        detailPanel.Controls.Add(lblDetail);

        root.Controls.Add(filterBar, 0, 0);
        root.Controls.Add(_lblStatus, 0, 1);
        root.Controls.Add(_historyGrid, 0, 2);
        root.Controls.Add(detailPanel, 0, 3);
        Controls.Add(root);
    }

    public async Task LoadHistoryAsync()
    {
        _btnApply.Enabled = false;
        _lblStatus.Text = "Querying prediction history...";
        _lblStatus.ForeColor = ThemePalette.AccentBlue;

        try
        {
            DateTimeOffset? from = _chkDateFilter.Checked ? new DateTimeOffset(_dtFrom.Value.Date) : null;
            DateTimeOffset? to = _chkDateFilter.Checked ? new DateTimeOffset(_dtTo.Value.Date.AddDays(1).AddSeconds(-1)) : null;

            PredictionListResponse resp = await _apiClient.GetPredictionsAsync(
                limit: 200,
                offset: 0,
                search: _txtSearch.Text,
                riskCategory: _cboRiskFilter.SelectedItem?.ToString(),
                dateFrom: from,
                dateTo: to,
                sortBy: _cboSortBy.SelectedItem?.ToString() ?? "created_at",
                sortDir: _cboSortDir.SelectedItem?.ToString() ?? "desc");

            _loadedItems = resp.Items;
            _historyGrid.Rows.Clear();
            foreach (PredictionResultResponse item in _loadedItems)
            {
                string sourceTag = item.IsSimulated ? $"{item.SourceType} [SIM]" : item.SourceType;
                int rowIdx = _historyGrid.Rows.Add(
                    item.PredictionId,
                    item.PredictionTimestamp.ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss"),
                    item.EquipmentId ?? "UNASSIGNED",
                    sourceTag,
                    item.RiskCategory,
                    item.ModelRiskScore.ToString("F4"),
                    $"{item.EstimatedHealthIndicator:F1}%",
                    item.PriorityScore.ToString("F1"));
                _historyGrid.Rows[rowIdx].Cells["RiskCategory"].Style.ForeColor = ThemePalette.GetRiskColor(item.RiskCategory);
            }

            _lblStatus.Text = _loadedItems.Count == 0
                ? "No matching prediction records found."
                : $"Showing {_loadedItems.Count} of {resp.Total} matching predictions.";
            _lblStatus.ForeColor = ThemePalette.RiskLow;
        }
        catch (Exception ex)
        {
            _lblStatus.Text = $"Failed to load history: {ex.Message}";
            _lblStatus.ForeColor = ThemePalette.RiskCritical;
        }
        finally
        {
            _btnApply.Enabled = true;
        }
    }

    private void ShowSelectedDetails()
    {
        if (_historyGrid.SelectedRows.Count == 0)
        {
            _txtDetails.Text = string.Empty;
            return;
        }
        int idx = _historyGrid.SelectedRows[0].Index;
        if (idx < 0 || idx >= _loadedItems.Count) return;

        PredictionResultResponse p = _loadedItems[idx];
        var sb = new StringBuilder();
        sb.AppendLine($"Prediction #{p.PredictionId} | Equipment: {p.EquipmentId ?? "UNASSIGNED"} | Risk: {p.RiskCategory} ({p.ModelRiskScore:F4}) | Est. Health: {p.EstimatedHealthIndicator:F1}% | Simulated: {p.IsSimulated}");
        sb.Append("Sensors -> ");
        sb.AppendLine(string.Join(", ", p.SensorReadings.Select(kv => $"{kv.Key}: {kv.Value}")));
        sb.AppendLine("Inspection Recommendations:");
        foreach (RecommendationItem r in p.Recommendations)
        {
            sb.AppendLine($"  - [{r.Priority}] {r.SuggestedInspection} (Trigger: {r.TriggerCondition})");
        }
        _txtDetails.Text = sb.ToString();
    }

    private void ExportLoadedToCsv()
    {
        if (_loadedItems.Count == 0)
        {
            MessageBox.Show(this, "No prediction records loaded to export.", "MachIntel", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        using var dlg = new SaveFileDialog
        {
            Filter = "CSV files (*.csv)|*.csv",
            FileName = $"machintel_history_{DateTime.Now:yyyyMMdd_HHmmss}.csv"
        };
        if (dlg.ShowDialog(this) == DialogResult.OK)
        {
            CsvImportService.ExportPredictions(dlg.FileName, _loadedItems);
            MessageBox.Show(this, $"Exported {_loadedItems.Count} predictions to:\n{dlg.FileName}", "MachIntel", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
    }
}
