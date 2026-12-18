using System.Net;
using System.Text;
using MachIntel.WinForms.Models;
using MachIntel.WinForms.Services;
using MachIntel.WinForms.Validation;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace MachIntel.Tests;

internal sealed class StubHttpMessageHandler : HttpMessageHandler
{
    private readonly Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> _handler;

    public StubHttpMessageHandler(Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> handler)
    {
        _handler = handler;
    }

    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        => _handler(request, cancellationToken);
}

[TestClass]
public sealed class MachIntelTests
{
    [TestMethod]
    public void InputValidator_AcceptsValidSensorObservation()
    {
        var (isValid, err, obs) = SensorInputValidator.ValidateFields(
            "CNC-01", "L", "298.1", "308.6", "1551", "42.8", "15");

        Assert.IsTrue(isValid, err);
        Assert.IsNotNull(obs);
        Assert.AreEqual("CNC-01", obs.EquipmentId);
        Assert.AreEqual("L", obs.ProductType);
        Assert.AreEqual(42.8, obs.TorqueNm, 1e-4);
    }

    [TestMethod]
    public void InputValidator_RejectsUnsupportedTypeAndInvalidRanges()
    {
        var (isValidType, errType, _) = SensorInputValidator.ValidateFields(
            "CNC-02", "X", "298.1", "308.6", "1551", "42.8", "15");
        Assert.IsFalse(isValidType);
        StringAssert.Contains(errType, "Unsupported product type");

        var (isValidNum, errNum, _) = SensorInputValidator.ValidateFields(
            "CNC-03", "M", "120.0", "308.6", "not_num", "-5", "15");
        Assert.IsFalse(isValidNum);
        StringAssert.Contains(errNum, "must be between");
    }

    [TestMethod]
    public void CsvImportService_ParsesValidAndInvalidBatchesCorrectly()
    {
        string validCsv =
            "equipment_id,Type,Air temperature [K],Process temperature [K],Rotational speed [rpm],Torque [Nm],Tool wear [min]\n" +
            "EQ-1,L,298.1,308.6,1551,42.8,15\n" +
            "EQ-2,M,299.0,309.5,1490,41.0,50\n";

        CsvParseSummary validSummary = CsvImportService.ParseAndValidateContent(validCsv);
        Assert.AreEqual(0, validSummary.MissingColumns.Count);
        Assert.AreEqual(2, validSummary.TotalRows);
        Assert.AreEqual(2, validSummary.ValidCount);
        Assert.AreEqual(0, validSummary.InvalidCount);

        string mixedCsv =
            "equipment_id,Type,Air temperature [K],Process temperature [K],Rotational speed [rpm],Torque [Nm],Tool wear [min]\n" +
            "EQ-1,L,298.1,308.6,1551,42.8,15\n" +
            "EQ-2,Z,298.1,308.6,1551,42.8,15\n" +
            "EQ-3,M,,308.6,bad,42.8,15\n";

        CsvParseSummary mixedSummary = CsvImportService.ParseAndValidateContent(mixedCsv);
        Assert.AreEqual(3, mixedSummary.TotalRows);
        Assert.AreEqual(1, mixedSummary.ValidCount);
        Assert.AreEqual(2, mixedSummary.InvalidCount);
    }

    [TestMethod]
    public void CsvImportService_DetectsMissingRequiredColumnsAndSanitizesFormulas()
    {
        string incompleteCsv = "Type,Torque [Nm]\nL,40.0\n";
        CsvParseSummary summary = CsvImportService.ParseAndValidateContent(incompleteCsv);
        Assert.IsTrue(summary.MissingColumns.Count >= 4);

        Assert.AreEqual("'=CMD()", CsvImportService.SanitizeCsvCell("=CMD()"));
        Assert.AreEqual("'+1+2", CsvImportService.SanitizeCsvCell("+1+2"));
        Assert.AreEqual("CNC-01", CsvImportService.SanitizeCsvCell("CNC-01"));
    }

    [TestMethod]
    public async Task ApiClient_DeserializesPredictionResponseCorrectly()
    {
        const string json = """
        {
          "prediction_id": 42,
          "observation_id": 42,
          "equipment_id": "CNC-TEST-01",
          "predicted_failure": 1,
          "model_risk_score": 0.8421,
          "risk_category": "Critical",
          "estimated_health_indicator": 15.79,
          "priority_score": 89.5,
          "is_simulated": false,
          "source_type": "single",
          "sensor_readings": { "Type": "L", "Torque [Nm]": 64.5 },
          "recommendations": [
            {
              "trigger_condition": "High torque",
              "suggested_inspection": "Review mechanical load",
              "priority": "High",
              "explanation": "Exceeded p95",
              "threshold_provenance": "Dataset-derived"
            }
          ],
          "local_explanations": [
            { "feature": "Torque [Nm]", "input_value": 64.5, "baseline_value": 40.1, "risk_delta": 0.421 }
          ],
          "prediction_timestamp": "2026-12-18T12:00:00Z",
          "model_version": "machintel-v1.0.0"
        }
        """;

        using var http = new HttpClient(new StubHttpMessageHandler((_, _) =>
            Task.FromResult(new HttpResponseMessage(HttpStatusCode.Created)
            {
                Content = new StringContent(json, Encoding.UTF8, "application/json")
            })));

        using var api = new MachIntelApiClient("http://127.0.0.1:8000", http);
        var input = new SensorObservationInput
        {
            EquipmentId = "CNC-TEST-01",
            ProductType = "L",
            AirTempK = 303.2,
            ProcessTempK = 310.7,
            RotationalSpeedRpm = 1275,
            TorqueNm = 64.5,
            ToolWearMin = 225
        };

        PredictionResultResponse result = await api.PredictSingleAsync(input);
        Assert.AreEqual(42, result.PredictionId);
        Assert.AreEqual("Critical", result.RiskCategory);
        Assert.AreEqual(0.8421, result.ModelRiskScore, 1e-4);
        Assert.AreEqual(1, result.Recommendations.Count);
        Assert.AreEqual(1, result.LocalExplanations.Count);
    }

    [TestMethod]
    public async Task ApiClient_HandlesServerErrorsTimeoutsAndInvalidJson()
    {
        // 1. 503 Unavailable
        using var http503 = new HttpClient(new StubHttpMessageHandler((_, _) =>
            Task.FromResult(new HttpResponseMessage(HttpStatusCode.ServiceUnavailable)
            {
                Content = new StringContent("{\"detail\":\"Model unavailable\"}", Encoding.UTF8, "application/json")
            })));
        using var api503 = new MachIntelApiClient("http://127.0.0.1:8000", http503);
        var ex503 = await Assert.ThrowsExceptionAsync<MachIntelApiException>(() => api503.GetHealthAsync());
        Assert.AreEqual(503, ex503.StatusCode);

        // 2. Timeout simulation
        using var httpTimeout = new HttpClient(new StubHttpMessageHandler((_, _) =>
            throw new TaskCanceledException("Simulated timeout")));
        using var apiTimeout = new MachIntelApiClient("http://127.0.0.1:8000", httpTimeout);
        var exTimeout = await Assert.ThrowsExceptionAsync<MachIntelApiException>(() => apiTimeout.GetHealthAsync());
        StringAssert.Contains(exTimeout.Message, "timed out");

        // 3. Invalid JSON response
        using var httpBadJson = new HttpClient(new StubHttpMessageHandler((_, _) =>
            Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent("NOT_VALID_JSON", Encoding.UTF8, "application/json")
            })));
        using var apiBadJson = new MachIntelApiClient("http://127.0.0.1:8000", httpBadJson);
        var exJson = await Assert.ThrowsExceptionAsync<MachIntelApiException>(() => apiBadJson.GetHealthAsync());
        StringAssert.Contains(exJson.Message, "invalid JSON");
    }
}
