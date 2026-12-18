using System.Text.Json.Serialization;

namespace MachIntel.WinForms.Models;

public sealed class HealthResponse
{
    [JsonPropertyName("status")]
    public string Status { get; set; } = string.Empty;

    [JsonPropertyName("service")]
    public string Service { get; set; } = string.Empty;

    [JsonPropertyName("version")]
    public string Version { get; set; } = string.Empty;

    [JsonPropertyName("database_connected")]
    public bool DatabaseConnected { get; set; }

    [JsonPropertyName("model_available")]
    public bool ModelAvailable { get; set; }

    [JsonPropertyName("model_version")]
    public string ModelVersion { get; set; } = string.Empty;

    [JsonPropertyName("timestamp_utc")]
    public string TimestampUtc { get; set; } = string.Empty;
}

public sealed class ModelInfoResponse
{
    [JsonPropertyName("model_version")]
    public string ModelVersion { get; set; } = string.Empty;

    [JsonPropertyName("selected_model_family")]
    public string? SelectedModelFamily { get; set; }

    [JsonPropertyName("calibration")]
    public string? Calibration { get; set; }

    [JsonPropertyName("threshold")]
    public double Threshold { get; set; }

    [JsonPropertyName("trained_at_utc")]
    public string? TrainedAtUtc { get; set; }

    [JsonPropertyName("calibration_note")]
    public string? CalibrationNote { get; set; }
}

public sealed class SensorObservationInput
{
    [JsonPropertyName("equipment_id")]
    public string? EquipmentId { get; set; }

    [JsonPropertyName("product_type")]
    public string ProductType { get; set; } = "L";

    [JsonPropertyName("air_temp_k")]
    public double AirTempK { get; set; }

    [JsonPropertyName("process_temp_k")]
    public double ProcessTempK { get; set; }

    [JsonPropertyName("rotational_speed_rpm")]
    public double RotationalSpeedRpm { get; set; }

    [JsonPropertyName("torque_nm")]
    public double TorqueNm { get; set; }

    [JsonPropertyName("tool_wear_min")]
    public double ToolWearMin { get; set; }
}

public sealed class BatchPredictionRequest
{
    [JsonPropertyName("observations")]
    public List<SensorObservationInput> Observations { get; set; } = new();
}

public sealed class RecommendationItem
{
    [JsonPropertyName("trigger_condition")]
    public string TriggerCondition { get; set; } = string.Empty;

    [JsonPropertyName("suggested_inspection")]
    public string SuggestedInspection { get; set; } = string.Empty;

    [JsonPropertyName("priority")]
    public string Priority { get; set; } = string.Empty;

    [JsonPropertyName("explanation")]
    public string Explanation { get; set; } = string.Empty;

    [JsonPropertyName("threshold_provenance")]
    public string ThresholdProvenance { get; set; } = string.Empty;

    [JsonPropertyName("disclaimer")]
    public string Disclaimer { get; set; } = string.Empty;
}

public sealed class FeatureContributionItem
{
    [JsonPropertyName("feature")]
    public string Feature { get; set; } = string.Empty;

    [JsonPropertyName("input_value")]
    public object? InputValue { get; set; }

    [JsonPropertyName("baseline_value")]
    public object? BaselineValue { get; set; }

    [JsonPropertyName("risk_delta")]
    public double RiskDelta { get; set; }
}

public sealed class PredictionResultResponse
{
    [JsonPropertyName("prediction_id")]
    public int PredictionId { get; set; }

    [JsonPropertyName("observation_id")]
    public int ObservationId { get; set; }

    [JsonPropertyName("equipment_id")]
    public string? EquipmentId { get; set; }

    [JsonPropertyName("predicted_failure")]
    public int PredictedFailure { get; set; }

    [JsonPropertyName("model_risk_score")]
    public double ModelRiskScore { get; set; }

    [JsonPropertyName("risk_category")]
    public string RiskCategory { get; set; } = string.Empty;

    [JsonPropertyName("estimated_health_indicator")]
    public double EstimatedHealthIndicator { get; set; }

    [JsonPropertyName("health_indicator_note")]
    public string HealthIndicatorNote { get; set; } = string.Empty;

    [JsonPropertyName("priority_score")]
    public double PriorityScore { get; set; }

    [JsonPropertyName("is_simulated")]
    public bool IsSimulated { get; set; }

    [JsonPropertyName("source_type")]
    public string SourceType { get; set; } = string.Empty;

    [JsonPropertyName("sensor_readings")]
    public Dictionary<string, object?> SensorReadings { get; set; } = new();

    [JsonPropertyName("recommendations")]
    public List<RecommendationItem> Recommendations { get; set; } = new();

    [JsonPropertyName("local_explanations")]
    public List<FeatureContributionItem> LocalExplanations { get; set; } = new();

    [JsonPropertyName("prediction_timestamp")]
    public DateTimeOffset PredictionTimestamp { get; set; }

    [JsonPropertyName("model_version")]
    public string ModelVersion { get; set; } = string.Empty;
}

public sealed class BatchPredictionResponse
{
    [JsonPropertyName("total_processed")]
    public int TotalProcessed { get; set; }

    [JsonPropertyName("high_or_critical_count")]
    public int HighOrCriticalCount { get; set; }

    [JsonPropertyName("predictions")]
    public List<PredictionResultResponse> Predictions { get; set; } = new();
}

public sealed class PredictionListResponse
{
    [JsonPropertyName("total")]
    public int Total { get; set; }

    [JsonPropertyName("limit")]
    public int Limit { get; set; }

    [JsonPropertyName("offset")]
    public int Offset { get; set; }

    [JsonPropertyName("items")]
    public List<PredictionResultResponse> Items { get; set; } = new();
}

public sealed class AlertItemResponse
{
    [JsonPropertyName("alert_id")]
    public int AlertId { get; set; }

    [JsonPropertyName("prediction_id")]
    public int PredictionId { get; set; }

    [JsonPropertyName("equipment_id")]
    public string? EquipmentId { get; set; }

    [JsonPropertyName("severity")]
    public string Severity { get; set; } = string.Empty;

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;

    [JsonPropertyName("is_acknowledged")]
    public bool IsAcknowledged { get; set; }

    [JsonPropertyName("is_simulated")]
    public bool IsSimulated { get; set; }

    [JsonPropertyName("created_at")]
    public DateTimeOffset CreatedAt { get; set; }
}

public sealed class DashboardSummaryResponse
{
    [JsonPropertyName("total_observations")]
    public int TotalObservations { get; set; }

    [JsonPropertyName("historical_observations")]
    public int HistoricalObservations { get; set; }

    [JsonPropertyName("simulated_observations")]
    public int SimulatedObservations { get; set; }

    [JsonPropertyName("registered_equipment_count")]
    public int RegisteredEquipmentCount { get; set; }

    [JsonPropertyName("low_risk_count")]
    public int LowRiskCount { get; set; }

    [JsonPropertyName("moderate_risk_count")]
    public int ModerateRiskCount { get; set; }

    [JsonPropertyName("high_risk_count")]
    public int HighRiskCount { get; set; }

    [JsonPropertyName("critical_alert_count")]
    public int CriticalAlertCount { get; set; }

    [JsonPropertyName("unacknowledged_alerts")]
    public int UnacknowledgedAlerts { get; set; }

    [JsonPropertyName("last_analysis_timestamp")]
    public DateTimeOffset? LastAnalysisTimestamp { get; set; }

    [JsonPropertyName("model_available")]
    public bool ModelAvailable { get; set; }

    [JsonPropertyName("model_version")]
    public string? ModelVersion { get; set; }

    [JsonPropertyName("average_health_indicator")]
    public double? AverageHealthIndicator { get; set; }

    [JsonPropertyName("recent_observations")]
    public List<PredictionResultResponse> RecentObservations { get; set; } = new();
}

public sealed class CsvRowPreview
{
    public int RowNumber { get; set; }
    public string EquipmentId { get; set; } = string.Empty;
    public string ProductType { get; set; } = string.Empty;
    public string AirTempRaw { get; set; } = string.Empty;
    public string ProcessTempRaw { get; set; } = string.Empty;
    public string RotationalSpeedRaw { get; set; } = string.Empty;
    public string TorqueRaw { get; set; } = string.Empty;
    public string ToolWearRaw { get; set; } = string.Empty;
    public bool IsValid { get; set; }
    public string ValidationMessage { get; set; } = "Valid";
    public SensorObservationInput? ParsedObservation { get; set; }
}

public sealed class CsvParseSummary
{
    public string FilePath { get; set; } = string.Empty;
    public int TotalRows { get; set; }
    public int ValidCount { get; set; }
    public int InvalidCount { get; set; }
    public List<string> MissingColumns { get; set; } = new();
    public List<CsvRowPreview> Rows { get; set; } = new();
}

public sealed class AppSettings
{
    public string BackendBaseUrl { get; set; } = "http://127.0.0.1:8000";
    public int RequestTimeoutSeconds { get; set; } = 15;
}
