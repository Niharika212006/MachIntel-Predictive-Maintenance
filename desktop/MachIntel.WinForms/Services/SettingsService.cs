using System.Text.Json;
using MachIntel.WinForms.Models;

namespace MachIntel.WinForms.Services;

public static class SettingsService
{
    private static string SettingsFilePath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "MachIntel",
        "desktop_settings.json");

    public static AppSettings Load()
    {
        try
        {
            if (File.Exists(SettingsFilePath))
            {
                string json = File.ReadAllText(SettingsFilePath);
                AppSettings? loaded = JsonSerializer.Deserialize<AppSettings>(json);
                if (loaded is not null && !string.IsNullOrWhiteSpace(loaded.BackendBaseUrl))
                {
                    return loaded;
                }
            }
        }
        catch
        {
            // Fall back cleanly to defaults if settings file is corrupted
        }
        return new AppSettings();
    }

    public static void Save(AppSettings settings)
    {
        string? dir = Path.GetDirectoryName(SettingsFilePath);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }
        string json = JsonSerializer.Serialize(settings, new JsonSerializerOptions { WriteIndented = true });
        File.WriteAllText(SettingsFilePath, json);
    }
}
