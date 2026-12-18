using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;

namespace MachIntel.WinForms.UI;

public sealed class CsvImportControl : UserControl
{
    private readonly MachIntelApiClient _apiClient;
    private readonly Action _onBatchCompleted;
    private readonly Label _lblFileSummary;
    private readonly DataGridView _previewGrid;
    private readonly ListBox _lstErrors;
    private readonly ProgressBar _progressBar;
    private readonly Button _btnBrowse;
    private readonly Button _btnLoadValidSample;
    private readonly Button _btnLoadInvalidSample;
    private readonly Button _btnRunBatch;
    private readonly Button _btnCancel;
    private readonly Button _btnExportValidation;

    private CsvParseSummary? _currentSummary;
    private CancellationTokenSource? _batchCts;

    public CsvImportControl(MachIntelApiClient apiClient, Action onBatchCompleted)
    {
        _apiClient = apiClient;
        _onBatchCompleted = onBatchCompleted;
        BackColor = ThemePalette.Background;
        Dock = DockStyle.Fill;
        Padding = new Padding(16);

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            RowCount = 4,
            ColumnCount = 1
        };
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 46));
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 32));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 68));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 32));

        var toolbar = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight,
            WrapContents = false
        };

        _btnBrowse = ThemePalette.CreateActionButton("Browse CSV...", Color.FromArgb(2, 132, 199));
        _btnBrowse.Click += (_, _) => BrowseCsvFile();

        _btnLoadValidSample = ThemePalette.CreateActionButton("Load Valid Sample", Color.FromArgb(51, 65, 85));
        _btnLoadValidSample.Click += (_, _) => LoadSampleFile("valid_sensor_batch.csv");

        _btnLoadInvalidSample = ThemePalette.CreateActionButton("Load Invalid Sample", Color.FromArgb(51, 65, 85));
        _btnLoadInvalidSample.Click += (_, _) => LoadSampleFile("invalid_sensor_batch.csv");

        _btnRunBatch = ThemePalette.CreateActionButton("Run Batch Prediction", Color.FromArgb(22, 163, 74));
        _btnRunBatch.Enabled = false;
        _btnRunBatch.Click += async (_, _) => await RunBatchPredictionAsync();

        _btnCancel = ThemePalette.CreateActionButton("Cancel", Color.FromArgb(185, 28, 28));
        _btnCancel.Enabled = false;
        _btnCancel.Click += (_, _) => _batchCts?.Cancel();

        _btnExportValidation = ThemePalette.CreateActionButton("Export Validation Results", Color.FromArgb(71, 85, 105));
        _btnExportValidation.Enabled = false;
        _btnExportValidation.Click += (_, _) => ExportValidationResults();

        toolbar.Controls.AddRange(new Control[]
        {
            _btnBrowse, _btnLoadValidSample, _btnLoadInvalidSample, _btnRunBatch, _btnCancel, _btnExportValidation
        });

        var statusRow = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2 };
        statusRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 75));
        statusRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 25));

        _lblFileSummary = new Label
        {
            Dock = DockStyle.Fill,
            Text = "Select a CSV file or load a sample CSV to validate and preview sensor records.",
            ForeColor = ThemePalette.TextMuted,
            Font = ThemePalette.BodyFont,
            TextAlign = ContentAlignment.MiddleLeft
        };
        _progressBar = new ProgressBar
        {
            Dock = DockStyle.Fill,
            Style = ProgressBarStyle.Continuous,
            Minimum = 0,
            Maximum = 100
        };
        statusRow.Controls.Add(_lblFileSummary, 0, 0);
        statusRow.Controls.Add(_progressBar, 1, 0);

        _previewGrid = new DataGridView { Dock = DockStyle.Fill };
        ThemePalette.StyleDataGrid(_previewGrid);
        _previewGrid.Columns.Add("Row", "Row");
        _previewGrid.Columns.Add("Equipment", "Equipment ID");
        _previewGrid.Columns.Add("Type", "Type");
        _previewGrid.Columns.Add("Air", "Air Temp [K]");
        _previewGrid.Columns.Add("Process", "Process Temp [K]");
        _previewGrid.Columns.Add("RPM", "Speed [rpm]");
        _previewGrid.Columns.Add("Torque", "Torque [Nm]");
        _previewGrid.Columns.Add("Wear", "Tool Wear [min]");
        _previewGrid.Columns.Add("Status", "Validation");
        _previewGrid.Columns["Row"]!.FillWeight = 6;
        _previewGrid.Columns["Type"]!.FillWeight = 7;
        _previewGrid.Columns["Status"]!.FillWeight = 22;

        var errPanel = new Panel { Dock = DockStyle.Fill, Padding = new Padding(0, 8, 0, 0) };
        var lblErr = new Label
        {
            Text = "Row-Specific Validation Diagnostics",
            Font = ThemePalette.SubHeadingFont,
            ForeColor = ThemePalette.TextPrimary,
            Dock = DockStyle.Top,
            Height = 24
        };
        _lstErrors = new ListBox
        {
            Dock = DockStyle.Fill,
            BackColor = ThemePalette.SurfaceAlt,
            ForeColor = ThemePalette.RiskModerate,
            BorderStyle = BorderStyle.FixedSingle,
            Font = ThemePalette.BodyFont
        };
        errPanel.Controls.Add(_lstErrors);
        errPanel.Controls.Add(lblErr);

        root.Controls.Add(toolbar, 0, 0);
        root.Controls.Add(statusRow, 0, 1);
        root.Controls.Add(_previewGrid, 0, 2);
        root.Controls.Add(errPanel, 0, 3);
        Controls.Add(root);
    }

    private void BrowseCsvFile()
    {
        using var dlg = new OpenFileDialog
        {
            Filter = "CSV files (*.csv)|*.csv|All files (*.*)|*.*",
            Title = "Select Sensor Data CSV"
        };
        string? samplesDir = FindSamplesDirectory();
        if (samplesDir is not null) dlg.InitialDirectory = samplesDir;

        if (dlg.ShowDialog(this) == DialogResult.OK)
        {
            LoadCsvFromPath(dlg.FileName);
        }
    }

    private void LoadSampleFile(string fileName)
    {
        string? samplesDir = FindSamplesDirectory();
        if (samplesDir is null)
        {
            MessageBox.Show(this, "Could not locate data/samples directory automatically. Use Browse CSV instead.", "MachIntel", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        string fullPath = Path.Combine(samplesDir, fileName);
        if (!File.Exists(fullPath))
        {
            MessageBox.Show(this, $"Sample file not found: {fullPath}", "MachIntel", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        LoadCsvFromPath(fullPath);
    }

    private static string? FindSamplesDirectory()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        for (int i = 0; i < 8 && dir is not null; i++)
        {
            string candidate = Path.Combine(dir.FullName, "data", "samples");
            if (Directory.Exists(candidate)) return candidate;
            dir = dir.Parent;
        }
        return null;
    }

    private void LoadCsvFromPath(string path)
    {
        _previewGrid.Rows.Clear();
        _lstErrors.Items.Clear();
        _progressBar.Value = 0;

        try
        {
            CsvParseSummary summary = CsvImportService.ParseAndValidate(path);
            _currentSummary = summary;

            if (summary.MissingColumns.Count > 0)
            {
                _lblFileSummary.Text = $"Schema Error in {Path.GetFileName(path)}: Missing columns -> {string.Join(", ", summary.MissingColumns)}";
                _lblFileSummary.ForeColor = ThemePalette.RiskCritical;
                _lstErrors.Items.Add($"Missing required columns: {string.Join(", ", summary.MissingColumns)}");
                _btnRunBatch.Enabled = false;
                _btnExportValidation.Enabled = false;
                return;
            }

            foreach (CsvRowPreview r in summary.Rows)
            {
                int idx = _previewGrid.Rows.Add(
                    r.RowNumber,
                    r.EquipmentId,
                    r.ProductType,
                    r.AirTempRaw,
                    r.ProcessTempRaw,
                    r.RotationalSpeedRaw,
                    r.TorqueRaw,
                    r.ToolWearRaw,
                    r.IsValid ? "VALID" : "INVALID");
                _previewGrid.Rows[idx].Cells["Status"].Style.ForeColor = r.IsValid
                    ? ThemePalette.RiskLow
                    : ThemePalette.RiskCritical;

                if (!r.IsValid)
                {
                    _lstErrors.Items.Add($"Row {r.RowNumber}: {r.ValidationMessage}");
                }
            }

            if (_lstErrors.Items.Count == 0)
            {
                _lstErrors.Items.Add("No validation errors detected. All rows conform to schema and physical range checks.");
            }

            _lblFileSummary.Text = $"Loaded {Path.GetFileName(path)}: {summary.TotalRows} rows ({summary.ValidCount} valid, {summary.InvalidCount} invalid).";
            _lblFileSummary.ForeColor = summary.InvalidCount > 0 ? ThemePalette.RiskModerate : ThemePalette.RiskLow;
            _btnRunBatch.Enabled = summary.ValidCount > 0;
            _btnExportValidation.Enabled = summary.TotalRows > 0;
        }
        catch (Exception ex)
        {
            _lblFileSummary.Text = $"Failed to read CSV: {ex.Message}";
            _lblFileSummary.ForeColor = ThemePalette.RiskCritical;
            _btnRunBatch.Enabled = false;
            _btnExportValidation.Enabled = false;
        }
    }

    private async Task RunBatchPredictionAsync()
    {
        if (_currentSummary is null) return;
        List<SensorObservationInput> validObs = _currentSummary.Rows
            .Where(r => r.IsValid && r.ParsedObservation is not null)
            .Select(r => r.ParsedObservation!)
            .ToList();
        if (validObs.Count == 0) return;

        _batchCts?.Cancel();
        _batchCts = new CancellationTokenSource();
        CancellationToken ct = _batchCts.Token;

        _btnRunBatch.Enabled = false;
        _btnBrowse.Enabled = false;
        _btnCancel.Enabled = true;
        _progressBar.Value = 15;
        _lblFileSummary.Text = $"Submitting {validObs.Count} valid observations to MachIntel API...";
        _lblFileSummary.ForeColor = ThemePalette.AccentBlue;

        try
        {
            // Process in chunks of 250 for responsive progress feedback
            const int chunkSize = 250;
            int processed = 0;
            int highOrCritical = 0;

            for (int i = 0; i < validObs.Count; i += chunkSize)
            {
                ct.ThrowIfCancellationRequested();
                List<SensorObservationInput> chunk = validObs.Skip(i).Take(chunkSize).ToList();
                BatchPredictionResponse resp = await _apiClient.PredictBatchAsync(chunk, ct);
                processed += resp.TotalProcessed;
                highOrCritical += resp.HighOrCriticalCount;
                _progressBar.Value = Math.Min(100, (int)Math.Round(processed * 100.0 / validObs.Count));
            }

            _lblFileSummary.Text = $"Batch prediction complete: {processed} persisted to SQLite ({highOrCritical} High/Critical alerts).";
            _lblFileSummary.ForeColor = ThemePalette.RiskLow;
            _onBatchCompleted();
        }
        catch (OperationCanceledException)
        {
            _lblFileSummary.Text = "Batch prediction cancelled by user.";
            _lblFileSummary.ForeColor = ThemePalette.RiskModerate;
        }
        catch (Exception ex)
        {
            _lblFileSummary.Text = $"Batch prediction failed: {ex.Message}";
            _lblFileSummary.ForeColor = ThemePalette.RiskCritical;
        }
        finally
        {
            _btnRunBatch.Enabled = validObs.Count > 0;
            _btnBrowse.Enabled = true;
            _btnCancel.Enabled = false;
        }
    }

    private void ExportValidationResults()
    {
        if (_currentSummary is null || _currentSummary.Rows.Count == 0) return;
        using var dlg = new SaveFileDialog
        {
            Filter = "CSV files (*.csv)|*.csv",
            FileName = $"validation_report_{DateTime.Now:yyyyMMdd_HHmmss}.csv"
        };
        if (dlg.ShowDialog(this) == DialogResult.OK)
        {
            CsvImportService.ExportValidationReport(dlg.FileName, _currentSummary.Rows);
            MessageBox.Show(this, $"Exported validation report to:\n{dlg.FileName}", "MachIntel", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
    }
}
