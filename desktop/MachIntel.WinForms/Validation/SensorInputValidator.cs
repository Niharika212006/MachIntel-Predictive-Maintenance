using System.Globalization;
using MachIntel.WinForms.Models;

namespace MachIntel.WinForms.Validation;

public static class SensorInputValidator
{
    private static readonly HashSet<string> AllowedProductTypes = new(StringComparer.OrdinalIgnoreCase)
    {
        "L", "M", "H"
    };

    public static (bool IsValid, string ErrorMessage, SensorObservationInput? Observation) ValidateFields(
        string? equipmentId,
        string? productType,
        string? airTempRaw,
        string? processTempRaw,
        string? speedRaw,
        string? torqueRaw,
        string? toolWearRaw)
    {
        var errors = new List<string>();
        var normalizedType = (productType ?? string.Empty).Trim().ToUpperInvariant();
        if (!AllowedProductTypes.Contains(normalizedType))
        {
            errors.Add($"Unsupported product type '{productType}'. Expected L, M, or H.");
        }

        if (!TryParseRange(airTempRaw, 250.0, 360.0, "Air temperature [K]", out double airTemp, out string? airErr))
            errors.Add(airErr!);

        if (!TryParseRange(processTempRaw, 250.0, 380.0, "Process temperature [K]", out double procTemp, out string? procErr))
            errors.Add(procErr!);

        if (!TryParseRange(speedRaw, 0.0, 10000.0, "Rotational speed [rpm]", out double speed, out string? spdErr))
            errors.Add(spdErr!);

        if (!TryParseRange(torqueRaw, 0.0, 200.0, "Torque [Nm]", out double torque, out string? torErr))
            errors.Add(torErr!);

        if (!TryParseRange(toolWearRaw, 0.0, 500.0, "Tool wear [min]", out double wear, out string? wearErr))
            errors.Add(wearErr!);

        if (errors.Count > 0)
        {
            return (false, string.Join(" ", errors), null);
        }

        string? cleanEq = string.IsNullOrWhiteSpace(equipmentId) ? null : equipmentId.Trim();
        if (cleanEq is { Length: > 64 })
        {
            return (false, "Equipment ID must be 64 characters or fewer.", null);
        }

        return (
            true,
            string.Empty,
            new SensorObservationInput
            {
                EquipmentId = cleanEq,
                ProductType = normalizedType,
                AirTempK = airTemp,
                ProcessTempK = procTemp,
                RotationalSpeedRpm = speed,
                TorqueNm = torque,
                ToolWearMin = wear
            }
        );
    }

    private static bool TryParseRange(
        string? raw,
        double min,
        double max,
        string label,
        out double value,
        out string? error)
    {
        value = 0.0;
        if (string.IsNullOrWhiteSpace(raw))
        {
            error = $"{label} is missing.";
            return false;
        }
        if (!double.TryParse(raw.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out value) || double.IsNaN(value) || double.IsInfinity(value))
        {
            error = $"{label} '{raw}' is not a valid number.";
            return false;
        }
        if (value < min || value > max)
        {
            error = $"{label} ({value}) must be between {min} and {max}.";
            return false;
        }
        error = null;
        return true;
    }
}
