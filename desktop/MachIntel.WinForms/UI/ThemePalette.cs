namespace MachIntel.WinForms.UI;

public static class ThemePalette
{
    public static readonly Color Background = Color.FromArgb(15, 23, 42);
    public static readonly Color Surface = Color.FromArgb(30, 41, 59);
    public static readonly Color SurfaceAlt = Color.FromArgb(24, 34, 50);
    public static readonly Color Border = Color.FromArgb(51, 65, 85);
    public static readonly Color TextPrimary = Color.FromArgb(248, 250, 252);
    public static readonly Color TextMuted = Color.FromArgb(148, 163, 184);
    public static readonly Color AccentBlue = Color.FromArgb(56, 189, 248);

    public static readonly Color RiskLow = Color.FromArgb(34, 197, 94);
    public static readonly Color RiskModerate = Color.FromArgb(245, 158, 11);
    public static readonly Color RiskHigh = Color.FromArgb(249, 115, 22);
    public static readonly Color RiskCritical = Color.FromArgb(239, 68, 68);

    public static readonly Font HeadingFont = new("Segoe UI", 12F, FontStyle.Bold);
    public static readonly Font SubHeadingFont = new("Segoe UI", 10F, FontStyle.Bold);
    public static readonly Font BodyFont = new("Segoe UI", 9.5F, FontStyle.Regular);
    public static readonly Font KpiValueFont = new("Segoe UI", 18F, FontStyle.Bold);

    public static Color GetRiskColor(string? category) => category switch
    {
        "Low" => RiskLow,
        "Moderate" => RiskModerate,
        "High" => RiskHigh,
        "Critical" => RiskCritical,
        _ => TextMuted
    };

    public static void StyleDataGrid(DataGridView grid)
    {
        grid.BackgroundColor = SurfaceAlt;
        grid.BorderStyle = BorderStyle.FixedSingle;
        grid.GridColor = Border;
        grid.EnableHeadersVisualStyles = false;
        grid.ColumnHeadersDefaultCellStyle.BackColor = Background;
        grid.ColumnHeadersDefaultCellStyle.ForeColor = TextPrimary;
        grid.ColumnHeadersDefaultCellStyle.Font = SubHeadingFont;
        grid.ColumnHeadersHeight = 34;
        grid.DefaultCellStyle.BackColor = Surface;
        grid.DefaultCellStyle.ForeColor = TextPrimary;
        grid.DefaultCellStyle.SelectionBackColor = Color.FromArgb(3, 105, 161);
        grid.DefaultCellStyle.SelectionForeColor = Color.White;
        grid.DefaultCellStyle.Font = BodyFont;
        grid.RowHeadersVisible = false;
        grid.AllowUserToAddRows = false;
        grid.AllowUserToDeleteRows = false;
        grid.ReadOnly = true;
        grid.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
        grid.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
    }

    public static Button CreateActionButton(string text, Color backColor)
    {
        var btn = new Button
        {
            Text = text,
            BackColor = backColor,
            ForeColor = Color.White,
            FlatStyle = FlatStyle.Flat,
            Font = new Font("Segoe UI", 9.5F, FontStyle.Bold),
            Height = 34,
            AutoSize = true,
            Padding = new Padding(12, 4, 12, 4),
            Cursor = Cursors.Hand
        };
        btn.FlatAppearance.BorderSize = 0;
        return btn;
    }
}
