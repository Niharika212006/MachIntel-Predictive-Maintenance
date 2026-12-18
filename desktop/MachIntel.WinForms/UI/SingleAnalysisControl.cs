using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;
using MachIntel.WinForms.Validation;

namespace MachIntel.WinForms.UI;

public sealed class SingleAnalysisControl : UserControl
{
    private readonly MachIntelApiClient _apiClient;
    private readonly Action _onPredictionCreated;

    private readonly TextBox _txtEquipmentId;
    private readonly ComboBox _cboProductType;
    private readonly TextBox _txtAirTemp;
    private readonly TextBox _txtProcessTemp;
    private readonly TextBox _txtSpeed;
    private readonly TextBox _txtTorque;
    private readonly TextBox _txtToolWear;
    private readonly Button _btnPredict;
    private readonly Label _lblStatus;

    private readonly Label _lblRiskCategory;
    private readonly Label _lblRiskScore;
    private readonly Label _lblHealthIndicator;
    private readonly Label _lblPredictedClass;
    private readonly DataGridView _explanationsGrid;
    private readonly DataGridView _recommendationsGrid;

    public SingleAnalysisControl(MachIntelApiClient apiClient, Action onPredictionCreated)
    {
        _apiClient = apiClient;
        _onPredictionCreated = onPredictionCreated;
        BackColor = ThemePalette.Background;
        Dock = DockStyle.Fill;
        Padding = new Padding(16);

        var split = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1 };
        split.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 360));
        split.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));

        // Left Input Card
        var leftCard = new Panel
        {
            Dock = DockStyle.Fill,
            BackColor = ThemePalette.Surface,
            Padding = new Padding(16),
            Margin = new Padding(0, 0, 12, 0)
        };
        var lblHeader = new Label
        {
            Text = "Individual Equipment Analysis",
            Font = ThemePalette.HeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            Dock = DockStyle.Top,
            Height = 32
        };

        var formLayout = new TableLayoutPanel
        {
            Dock = DockStyle.Top,
            ColumnCount = 2,
            RowCount = 8,
            AutoSize = true,
            Padding = new Padding(0, 8, 0, 8)
        };
        formLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 54));
        formLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 46));

        _txtEquipmentId = CreateInputRow(formLayout, 0, "Equipment ID (optional):", "CNC-MILL-01");
        _cboProductType = new ComboBox
        {
            Dock = DockStyle.Fill,
            DropDownStyle = ComboBoxStyle.DropDownList,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            Font = ThemePalette.BodyFont
        };
        _cboProductType.Items.AddRange(new object[] { "L", "M", "H" });
        _cboProductType.SelectedIndex = 0;
        AddRowControl(formLayout, 1, "Product Type:", _cboProductType);

        _txtAirTemp = CreateInputRow(formLayout, 2, "Air Temp [K]:", "300.0");
        _txtProcessTemp = CreateInputRow(formLayout, 3, "Process Temp [K]:", "310.0");
        _txtSpeed = CreateInputRow(formLayout, 4, "Rotational Speed [rpm]:", "1500");
        _txtTorque = CreateInputRow(formLayout, 5, "Torque [Nm]:", "40.0");
        _txtToolWear = CreateInputRow(formLayout, 6, "Tool Wear [min]:", "60");

        var btnPanel = new FlowLayoutPanel
        {
            Dock = DockStyle.Top,
            Height = 90,
            FlowDirection = FlowDirection.LeftToRight,
            Padding = new Padding(0, 8, 0, 0)
        };
        _btnPredict = ThemePalette.CreateActionButton("Analyse Equipment", Color.FromArgb(2, 132, 199));
        _btnPredict.Click += async (_, _) => await RunPredictionAsync();

        var btnNominal = ThemePalette.CreateActionButton("Nominal Preset", Color.FromArgb(51, 65, 85));
        btnNominal.Click += (_, _) => ApplyPreset("CNC-NOM-01", "M", "298.5", "309.0", "1540", "38.5", "45");

        var btnHighRisk = ThemePalette.CreateActionButton("High-Risk Preset", Color.FromArgb(180, 83, 9));
        btnHighRisk.Click += (_, _) => ApplyPreset("CNC-STRESS-07", "L", "303.2", "310.7", "1275", "64.8", "225");

        btnPanel.Controls.AddRange(new Control[] { _btnPredict, btnNominal, btnHighRisk });

        _lblStatus = new Label
        {
            Dock = DockStyle.Fill,
            Text = "Enter sensor telemetry and click Analyse Equipment.",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont
        };

        leftCard.Controls.Add(_lblStatus);
        leftCard.Controls.Add(btnPanel);
        leftCard.Controls.Add(formLayout);
        leftCard.Controls.Add(lblHeader);

        // Right Result Panel
        var rightPanel = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            RowCount = 3,
            ColumnCount = 1
        };
        rightPanel.RowStyles.Add(new RowStyle(SizeType.Absolute, 110));
        rightPanel.RowStyles.Add(new RowStyle(SizeType.Percent, 45));
        rightPanel.RowStyles.Add(new RowStyle(SizeType.Percent, 55));

        var resultSummary = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            ColumnCount = 4,
            RowCount = 1,
            BackColor = ThemePalette.Surface,
            Padding = new Padding(8)
        };
        for (int c = 0; c < 4; c++) resultSummary.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 25F));

        _lblRiskCategory = CreateMetricBox(resultSummary, 0, "Risk Category", "—");
        _lblRiskScore = CreateMetricBox(resultSummary, 1, "Model Risk Score", "—");
        _lblHealthIndicator = CreateMetricBox(resultSummary, 2, "Est. Health Indicator", "—");
        _lblPredictedClass = CreateMetricBox(resultSummary, 3, "Predicted Failure", "—");

        var expPanel = new Panel { Dock = DockStyle.Fill, Padding = new Padding(0, 8, 0, 4) };
        var lblExp = new Label
        {
            Text = "Feature Impact vs Training Median",
            Font = ThemePalette.SubHeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            Dock = DockStyle.Top,
            Height = 24
        };
        _explanationsGrid = new DataGridView { Dock = DockStyle.Fill };
        ThemePalette.StyleDataGrid(_explanationsGrid);
        _explanationsGrid.Columns.Add("Feature", "Sensor Feature");
        _explanationsGrid.Columns.Add("Input", "Input Value");
        _explanationsGrid.Columns.Add("Baseline", "Training Median");
        _explanationsGrid.Columns.Add("Delta", "Risk Delta");
        expPanel.Controls.Add(_explanationsGrid);
        expPanel.Controls.Add(lblExp);

        var recPanel = new Panel { Dock = DockStyle.Fill, Padding = new Padding(0, 6, 0, 0) };
        var lblRec = new Label
        {
            Text = "Suggested Inspections",
            Font = ThemePalette.SubHeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            Dock = DockStyle.Top,
            Height = 24
        };
        _recommendationsGrid = new DataGridView { Dock = DockStyle.Fill };
        ThemePalette.StyleDataGrid(_recommendationsGrid);
        _recommendationsGrid.Columns.Add("Priority", "Priority");
        _recommendationsGrid.Columns.Add("Trigger", "Triggering Condition");
        _recommendationsGrid.Columns.Add("Action", "Suggested Inspection");
        _recommendationsGrid.Columns.Add("Provenance", "Threshold Provenance");
        _recommendationsGrid.Columns["Priority"]!.FillWeight = 12;
        _recommendationsGrid.Columns["Trigger"]!.FillWeight = 30;
        _recommendationsGrid.Columns["Action"]!.FillWeight = 36;
        _recommendationsGrid.Columns["Provenance"]!.FillWeight = 22;
        recPanel.Controls.Add(_recommendationsGrid);
        recPanel.Controls.Add(lblRec);

        rightPanel.Controls.Add(resultSummary, 0, 0);
        rightPanel.Controls.Add(expPanel, 0, 1);
        rightPanel.Controls.Add(recPanel, 0, 2);

        split.Controls.Add(leftCard, 0, 0);
        split.Controls.Add(rightPanel, 1, 0);
        Controls.Add(split);
    }

    private static TextBox CreateInputRow(TableLayoutPanel layout, int row, string labelText, string defaultVal)
    {
        var txt = new TextBox
        {
            Text = defaultVal,
            Dock = DockStyle.Fill,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.TextPrimary,
            BorderStyle = BorderStyle.FixedSingle,
            Font = ThemePalette.BodyFont
        };
        AddRowControl(layout, row, labelText, txt);
        return txt;
    }

    private static void AddRowControl(TableLayoutPanel layout, int row, string labelText, Control ctrl)
    {
        var lbl = new Label
        {
            Text = labelText,
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            Dock = DockStyle.Fill,
            TextAlign = ContentAlignment.MiddleLeft
        };
        layout.Controls.Add(lbl, 0, row);
        layout.Controls.Add(ctrl, 1, row);
    }

    private static Label CreateMetricBox(TableLayoutPanel parent, int col, string title, string initial)
    {
        var panel = new Panel { Dock = DockStyle.Fill, BackColor = ThemePalette.SurfaceAlt, Margin = new Padding(4), Padding = new Padding(10) };
        var lblT = new Label { Text = title, ForeColor = ThemePalette.TextMuted, Font = ThemePalette.BodyFont, Dock = DockStyle.Top, Height = 22 };
        var lblV = new Label { Text = initial, ForeColor = ThemePalette.TextPrimary, Font = ThemePalette.KpiValueFont, Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft };
        panel.Controls.Add(lblV);
        panel.Controls.Add(lblT);
        parent.Controls.Add(panel, col, 0);
        return lblV;
    }

    private void ApplyPreset(string eq, string type, string air, string proc, string spd, string tor, string wear)
    {
        _txtEquipmentId.Text = eq;
        _cboProductType.SelectedItem = type;
        _txtAirTemp.Text = air;
        _txtProcessTemp.Text = proc;
        _txtSpeed.Text = spd;
        _txtTorque.Text = tor;
        _txtToolWear.Text = wear;
    }

    private async Task RunPredictionAsync()
    {
        var (isValid, err, obs) = SensorInputValidator.ValidateFields(
            _txtEquipmentId.Text,
            _cboProductType.SelectedItem?.ToString(),
            _txtAirTemp.Text,
            _txtProcessTemp.Text,
            _txtSpeed.Text,
            _txtTorque.Text,
            _txtToolWear.Text);

        if (!isValid || obs is null)
        {
            _lblStatus.Text = err;
            _lblStatus.ForeColor = ThemePalette.RiskCritical;
            return;
        }

        _btnPredict.Enabled = false;
        _lblStatus.Text = "Running ML risk assessment...";
        _lblStatus.ForeColor = ThemePalette.AccentBlue;

        try
        {
            PredictionResultResponse res = await _apiClient.PredictSingleAsync(obs);

            _lblRiskCategory.Text = res.RiskCategory;
            _lblRiskCategory.ForeColor = ThemePalette.GetRiskColor(res.RiskCategory);
            _lblRiskScore.Text = res.ModelRiskScore.ToString("F4");
            _lblRiskScore.ForeColor = ThemePalette.GetRiskColor(res.RiskCategory);
            _lblHealthIndicator.Text = $"{res.EstimatedHealthIndicator:F1}%";
            _lblHealthIndicator.ForeColor = ThemePalette.GetRiskColor(res.RiskCategory);
            _lblPredictedClass.Text = res.PredictedFailure == 1 ? "FAILURE (1)" : "NORMAL (0)";
            _lblPredictedClass.ForeColor = res.PredictedFailure == 1 ? ThemePalette.RiskCritical : ThemePalette.RiskLow;

            _explanationsGrid.Rows.Clear();
            foreach (FeatureContributionItem exp in res.LocalExplanations)
            {
                int idx = _explanationsGrid.Rows.Add(
                    exp.Feature,
                    exp.InputValue?.ToString() ?? "",
                    exp.BaselineValue?.ToString() ?? "",
                    (exp.RiskDelta >= 0 ? "+" : "") + exp.RiskDelta.ToString("F4"));
                _explanationsGrid.Rows[idx].Cells["Delta"].Style.ForeColor = exp.RiskDelta > 0.01
                    ? ThemePalette.RiskHigh
                    : (exp.RiskDelta < -0.01 ? ThemePalette.RiskLow : ThemePalette.TextMuted);
            }

            _recommendationsGrid.Rows.Clear();
            foreach (RecommendationItem rec in res.Recommendations)
            {
                int idx = _recommendationsGrid.Rows.Add(
                    rec.Priority,
                    rec.TriggerCondition,
                    rec.SuggestedInspection,
                    rec.ThresholdProvenance);
                _recommendationsGrid.Rows[idx].Cells["Priority"].Style.ForeColor = rec.Priority switch
                {
                    "Critical" => ThemePalette.RiskCritical,
                    "High" => ThemePalette.RiskHigh,
                    "Medium" => ThemePalette.RiskModerate,
                    _ => ThemePalette.RiskLow
                };
            }

            _lblStatus.Text = $"Prediction #{res.PredictionId} saved to SQLite ({res.ModelVersion}).";
            _lblStatus.ForeColor = ThemePalette.RiskLow;
            _onPredictionCreated();
        }
        catch (Exception ex)
        {
            _lblStatus.Text = $"Prediction failed: {ex.Message}";
            _lblStatus.ForeColor = ThemePalette.RiskCritical;
        }
        finally
        {
            _btnPredict.Enabled = true;
        }
    }
}
