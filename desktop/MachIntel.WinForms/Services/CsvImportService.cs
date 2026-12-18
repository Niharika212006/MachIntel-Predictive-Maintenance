using System.Globalization;
using System.Text;
using CsvHelper;
using CsvHelper.Configuration;
using MachIntel.WinForms.Models;
using MachIntel.WinForms.Validation;

namespace MachIntel.WinForms.Services;

public static class CsvImportService
{
    private static readonly string[] RequiredCanonicalColumns =
    {
        "Type",
        "Air temperature [K]",
        "Process temperature [K]",
        "Rotational speed [rpm]",
        "Torque [Nm]",
        "Tool wear [min]"
    };

    private static readonly Dictionary<string, string> HeaderAliases = new(StringComparer.OrdinalIgnoreCase)
    {
        ["type"] = "Type",
        ["product_type"] = "Type",
        ["product type"] = "Type",
        ["air temperature [k]"] = "Air temperature [K]",
        ["air_temp_k"] = "Air temperature [K]",
        ["air_temperature_k"] = "Air temperature [K]",
        ["process temperature [k]"] = "Process temperature [K]",
        ["process_temp_k"] = "Process temperature [K]",
        ["process_temperature_k"] = "Process temperature [K]",
        ["rotational speed [rpm]"] = "Rotational speed [rpm]",
        ["rotational_speed_rpm"] = "Rotational speed [rpm]",
        ["torque [nm]"] = "Torque [Nm]",
        ["torque_nm"] = "Torque [Nm]",
        ["tool wear [min]"] = "Tool wear [min]",
        ["tool_wear_min"] = "Tool wear [min]",
        ["equipment_id"] = "equipment_id",
        ["equipment id"] = "equipment_id",
        ["product id"] = "equipment_id"
    };

    private static readonly char[] FormulaPrefixes = { '=', '+', '-', '@', '\t', '\r' };

    public static string SanitizeCsvCell(object? value)
    {
        string text = value?.ToString() ?? string.Empty;
        if (text.Length > 0 && FormulaPrefixes.Contains(text[0]))
        {
            return "'" + text;
        }
        return text;
    }

    public static CsvParseSummary ParseAndValidate(string filePath)
    {
        using var reader = new StreamReader(filePath, Encoding.UTF8, detectEncodingFromByteOrderMarks: true);
        return ParseAndValidateReader(reader, filePath);
    }

    public static CsvParseSummary ParseAndValidateContent(string csvContent, string label = "memory.csv")
    {
        using var reader = new StringReader(csvContent);
        return ParseAndValidateReader(reader, label);
    }

    private static CsvParseSummary ParseAndValidateReader(TextReader textReader, string label)
    {
        var summary = new CsvParseSummary { FilePath = label };
        var config = new CsvConfiguration(CultureInfo.InvariantCulture)
        {
            HasHeaderRecord = true,
            MissingFieldFound = null,
            BadDataFound = null,
            TrimOptions = TrimOptions.Trim
        };

        using var csv = new CsvReader(textReader, config);
        if (!csv.Read() || !csv.ReadHeader() || csv.HeaderRecord is null || csv.HeaderRecord.Length == 0)
        {
            summary.MissingColumns.AddRange(RequiredCanonicalColumns);
            return summary;
        }

        var headerMap = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < csv.HeaderRecord.Length; i++)
        {
            string rawHeader = csv.HeaderRecord[i].Trim();
            if (HeaderAliases.TryGetValue(rawHeader, out string? canonical))
            {
                headerMap.TryAdd(canonical, i);
            }
        }

        foreach (string req in RequiredCanonicalColumns)
        {
            if (!headerMap.ContainsKey(req))
            {
                summary.MissingColumns.Add(req);
            }
        }

        if (summary.MissingColumns.Count > 0)
        {
            return summary;
        }

        int rowNum = 1;
        while (csv.Read())
        {
            rowNum++;
            string eqId = GetField(csv, headerMap, "equipment_id");
            string pType = GetField(csv, headerMap, "Type");
            string air = GetField(csv, headerMap, "Air temperature [K]");
            string proc = GetField(csv, headerMap, "Process temperature [K]");
            string speed = GetField(csv, headerMap, "Rotational speed [rpm]");
            string torque = GetField(csv, headerMap, "Torque [Nm]");
            string wear = GetField(csv, headerMap, "Tool wear [min]");

            var (isValid, errorMsg, obs) = SensorInputValidator.ValidateFields(
                eqId, pType, air, proc, speed, torque, wear);

            summary.Rows.Add(new CsvRowPreview
            {
                RowNumber = rowNum,
                EquipmentId = eqId,
                ProductType = pType,
                AirTempRaw = air,
                ProcessTempRaw = proc,
                RotationalSpeedRaw = speed,
                TorqueRaw = torque,
                ToolWearRaw = wear,
                IsValid = isValid,
                ValidationMessage = isValid ? "Valid" : errorMsg,
                ParsedObservation = obs
            });
        }

        summary.TotalRows = summary.Rows.Count;
        summary.ValidCount = summary.Rows.Count(r => r.IsValid);
        summary.InvalidCount = summary.Rows.Count(r => !r.IsValid);
        return summary;
    }

    public static void ExportValidationReport(string outputPath, IEnumerable<CsvRowPreview> rows)
    {
        using var writer = new StreamWriter(outputPath, append: false, Encoding.UTF8);
        using var csv = new CsvWriter(writer, CultureInfo.InvariantCulture);

        string[] headers =
        {
            "RowNumber", "EquipmentId", "Type", "AirTemp_K", "ProcessTemp_K",
            "RotationalSpeed_rpm", "Torque_Nm", "ToolWear_min", "IsValid", "ValidationMessage"
        };
        foreach (string h in headers)
        {
            csv.WriteField(SanitizeCsvCell(h));
        }
        csv.NextRecord();

        foreach (CsvRowPreview row in rows)
        {
            csv.WriteField(row.RowNumber);
            csv.WriteField(SanitizeCsvCell(row.EquipmentId));
            csv.WriteField(SanitizeCsvCell(row.ProductType));
            csv.WriteField(SanitizeCsvCell(row.AirTempRaw));
            csv.WriteField(SanitizeCsvCell(row.ProcessTempRaw));
            csv.WriteField(SanitizeCsvCell(row.RotationalSpeedRaw));
            csv.WriteField(SanitizeCsvCell(row.TorqueRaw));
            csv.WriteField(SanitizeCsvCell(row.ToolWearRaw));
            csv.WriteField(row.IsValid ? "VALID" : "INVALID");
            csv.WriteField(SanitizeCsvCell(row.ValidationMessage));
            csv.NextRecord();
        }
    }

    public static void ExportPredictions(string outputPath, IEnumerable<PredictionResultResponse> predictions)
    {
        using var writer = new StreamWriter(outputPath, append: false, Encoding.UTF8);
        using var csv = new CsvWriter(writer, CultureInfo.InvariantCulture);

        string[] headers =
        {
            "PredictionId", "TimestampUtc", "EquipmentId", "SourceType", "IsSimulated",
            "ProductType", "AirTemp_K", "ProcessTemp_K", "RotationalSpeed_rpm", "Torque_Nm",
            "ToolWear_min", "PredictedFailure", "ModelRiskScore", "RiskCategory",
            "EstimatedHealthIndicator", "PriorityScore", "TopRecommendation", "ModelVersion"
        };
        foreach (string h in headers)
        {
            csv.WriteField(SanitizeCsvCell(h));
        }
        csv.NextRecord();

        foreach (PredictionResultResponse item in predictions)
        {
            csv.WriteField(item.PredictionId);
            csv.WriteField(item.PredictionTimestamp.ToString("O", CultureInfo.InvariantCulture));
            csv.WriteField(SanitizeCsvCell(item.EquipmentId ?? "UNASSIGNED"));
            csv.WriteField(SanitizeCsvCell(item.SourceType));
            csv.WriteField(item.IsSimulated ? "YES" : "NO");
            csv.WriteField(SanitizeCsvCell(GetSensor(item, "Type")));
            csv.WriteField(SanitizeCsvCell(GetSensor(item, "Air temperature [K]")));
            csv.WriteField(SanitizeCsvCell(GetSensor(item, "Process temperature [K]")));
            csv.WriteField(SanitizeCsvCell(GetSensor(item, "Rotational speed [rpm]")));
            csv.WriteField(SanitizeCsvCell(GetSensor(item, "Torque [Nm]")));
            csv.WriteField(SanitizeCsvCell(GetSensor(item, "Tool wear [min]")));
            csv.WriteField(item.PredictedFailure);
            csv.WriteField(item.ModelRiskScore.ToString("F4", CultureInfo.InvariantCulture));
            csv.WriteField(SanitizeCsvCell(item.RiskCategory));
            csv.WriteField(item.EstimatedHealthIndicator.ToString("F2", CultureInfo.InvariantCulture));
            csv.WriteField(item.PriorityScore.ToString("F2", CultureInfo.InvariantCulture));
            csv.WriteField(SanitizeCsvCell(item.Recommendations.FirstOrDefault()?.SuggestedInspection ?? ""));
            csv.WriteField(SanitizeCsvCell(item.ModelVersion));
            csv.NextRecord();
        }
    }

    private static string GetSensor(PredictionResultResponse item, string key)
    {
        return item.SensorReadings.TryGetValue(key, out object? val) ? val?.ToString() ?? "" : "";
    }

    private static string GetField(CsvReader csv, Dictionary<string, int> headerMap, string canonicalKey)
    {
        if (!headerMap.TryGetValue(canonicalKey, out int idx))
        {
            return string.Empty;
        }
        return csv.TryGetField(idx, out string? val) ? (val ?? string.Empty).Trim() : string.Empty;
    }
}
