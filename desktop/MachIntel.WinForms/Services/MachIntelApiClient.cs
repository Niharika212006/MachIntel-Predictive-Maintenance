using System.Net.Http.Json;
using System.Text.Json;
using MachIntel.WinForms.Models;

namespace MachIntel.WinForms.Services;

public sealed class MachIntelApiException : Exception
{
    public int? StatusCode { get; }

    public MachIntelApiException(string message, int? statusCode = null, Exception? inner = null)
        : base(message, inner)
    {
        StatusCode = statusCode;
    }
}

public sealed class MachIntelApiClient : IDisposable
{
    private readonly HttpClient _httpClient;
    private readonly bool _ownsClient;
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true
    };

    public string BaseUrl { get; private set; }

    public MachIntelApiClient(string baseUrl = "http://127.0.0.1:8000", HttpClient? customClient = null, int timeoutSeconds = 20)
    {
        BaseUrl = NormalizeBaseUrl(baseUrl);
        if (customClient is not null)
        {
            _httpClient = customClient;
            _ownsClient = false;
        }
        else
        {
            _httpClient = new HttpClient
            {
                Timeout = TimeSpan.FromSeconds(Math.Clamp(timeoutSeconds, 3, 120))
            };
            _ownsClient = true;
        }
    }

    public void UpdateBaseUrl(string baseUrl)
    {
        BaseUrl = NormalizeBaseUrl(baseUrl);
    }

    private static string NormalizeBaseUrl(string baseUrl)
    {
        if (string.IsNullOrWhiteSpace(baseUrl))
            return "http://127.0.0.1:8000";
        return baseUrl.Trim().TrimEnd('/');
    }

    public async Task<HealthResponse> GetHealthAsync(CancellationToken ct = default)
    {
        return await GetAsync<HealthResponse>("/health", ct);
    }

    public async Task<ModelInfoResponse> GetModelInfoAsync(CancellationToken ct = default)
    {
        return await GetAsync<ModelInfoResponse>("/api/v1/model/info", ct);
    }

    public async Task<DashboardSummaryResponse> GetDashboardSummaryAsync(CancellationToken ct = default)
    {
        return await GetAsync<DashboardSummaryResponse>("/api/v1/dashboard/summary", ct);
    }

    public async Task<List<AlertItemResponse>> GetAlertsAsync(int limit = 25, CancellationToken ct = default)
    {
        return await GetAsync<List<AlertItemResponse>>($"/api/v1/alerts?limit={limit}", ct);
    }

    public async Task<PredictionResultResponse> PredictSingleAsync(SensorObservationInput input, CancellationToken ct = default)
    {
        return await PostAsync<SensorObservationInput, PredictionResultResponse>("/api/v1/predict", input, ct);
    }

    public async Task<BatchPredictionResponse> PredictBatchAsync(List<SensorObservationInput> observations, CancellationToken ct = default)
    {
        var req = new BatchPredictionRequest { Observations = observations };
        return await PostAsync<BatchPredictionRequest, BatchPredictionResponse>("/api/v1/predict/batch", req, ct);
    }

    public async Task<PredictionListResponse> GetPredictionsAsync(
        int limit = 100,
        int offset = 0,
        string? search = null,
        string? riskCategory = null,
        DateTimeOffset? dateFrom = null,
        DateTimeOffset? dateTo = null,
        string sortBy = "created_at",
        string sortDir = "desc",
        CancellationToken ct = default)
    {
        var query = new List<string>
        {
            $"limit={limit}",
            $"offset={offset}",
            $"sort_by={Uri.EscapeDataString(sortBy)}",
            $"sort_dir={Uri.EscapeDataString(sortDir)}"
        };
        if (!string.IsNullOrWhiteSpace(search))
            query.Add($"search={Uri.EscapeDataString(search.Trim())}");
        if (!string.IsNullOrWhiteSpace(riskCategory) && !riskCategory.Equals("All", StringComparison.OrdinalIgnoreCase))
            query.Add($"risk_category={Uri.EscapeDataString(riskCategory)}");
        if (dateFrom.HasValue)
            query.Add($"date_from={Uri.EscapeDataString(dateFrom.Value.UtcDateTime.ToString("O"))}");
        if (dateTo.HasValue)
            query.Add($"date_to={Uri.EscapeDataString(dateTo.Value.UtcDateTime.ToString("O"))}");

        string path = "/api/v1/predictions?" + string.Join("&", query);
        return await GetAsync<PredictionListResponse>(path, ct);
    }

    private async Task<T> GetAsync<T>(string relativePath, CancellationToken ct)
    {
        try
        {
            using HttpResponseMessage resp = await _httpClient.GetAsync(BaseUrl + relativePath, ct);
            return await DeserializeOrThrowAsync<T>(resp, ct);
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        {
            throw new MachIntelApiException("Backend API request timed out. Check if the FastAPI server is running.");
        }
        catch (HttpRequestException ex)
        {
            throw new MachIntelApiException($"Unable to connect to MachIntel API at {BaseUrl}: {ex.Message}", inner: ex);
        }
        catch (JsonException ex)
        {
            throw new MachIntelApiException("Received an invalid JSON response from the MachIntel API.", inner: ex);
        }
    }

    private async Task<TResp> PostAsync<TReq, TResp>(string relativePath, TReq body, CancellationToken ct)
    {
        try
        {
            using HttpResponseMessage resp = await _httpClient.PostAsJsonAsync(BaseUrl + relativePath, body, ct);
            return await DeserializeOrThrowAsync<TResp>(resp, ct);
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        {
            throw new MachIntelApiException("Backend API request timed out while processing predictions.");
        }
        catch (HttpRequestException ex)
        {
            throw new MachIntelApiException($"Unable to connect to MachIntel API at {BaseUrl}: {ex.Message}", inner: ex);
        }
        catch (JsonException ex)
        {
            throw new MachIntelApiException("Received an invalid JSON response from the MachIntel API.", inner: ex);
        }
    }

    private static async Task<T> DeserializeOrThrowAsync<T>(HttpResponseMessage resp, CancellationToken ct)
    {
        string raw = await resp.Content.ReadAsStringAsync(ct);
        if (!resp.IsSuccessStatusCode)
        {
            throw new MachIntelApiException(
                $"API returned HTTP {(int)resp.StatusCode} ({resp.ReasonPhrase}): {raw}",
                (int)resp.StatusCode);
        }

        T? parsed = JsonSerializer.Deserialize<T>(raw, JsonOptions);
        if (parsed is null)
        {
            throw new MachIntelApiException("API returned an empty JSON payload.");
        }
        return parsed;
    }

    public void Dispose()
    {
        if (_ownsClient)
        {
            _httpClient.Dispose();
        }
    }
}
