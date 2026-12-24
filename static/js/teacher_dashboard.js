document.addEventListener("DOMContentLoaded", () => {
    const dataEl = document.getElementById("teacherDashboardData");
    if (!dataEl || typeof Chart === "undefined") {
        return;
    }

    let chartData;
    try {
        chartData = JSON.parse(dataEl.textContent);
    } catch {
        return;
    }

    const palette = {
        primary: "#315fca",
        green: "#10b981",
        indigo: "#6366f1",
        amber: "#f59e0b",
        red: "#ef4444",
        grid: "#e2e8f0",
    };

    Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
    Chart.defaults.color = "#475569";

    const renderBar = (canvasId, info, label, color, borderColor, isPercent) => {
        const canvas = document.getElementById(canvasId);
        if (!canvas || !info || !info.labels.length) {
            return;
        }
        new Chart(canvas, {
            type: "bar",
            data: {
                labels: info.labels,
                datasets: [{
                    label,
                    data: info.values,
                    backgroundColor: color,
                    borderColor,
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 56,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    y: {
                        beginAtZero: true,
                        max: isPercent ? 100 : undefined,
                        ticks: {
                            callback: (v) => (isPercent ? `${v}%` : v),
                        },
                        grid: { color: palette.grid },
                    },
                    x: { grid: { display: false } },
                },
            },
        });
    };

    renderBar(
        "teacherSubjectChart",
        chartData.subjectPerformance,
        "Average (%)",
        "rgba(16, 185, 129, 0.82)",
        palette.green,
        true
    );
    renderBar(
        "teacherClassChart",
        chartData.classPerformance,
        "Average (%)",
        "rgba(49, 95, 202, 0.82)",
        palette.primary,
        true
    );
    renderBar(
        "teacherStudentChart",
        chartData.studentComparison,
        "Average (%)",
        "rgba(99, 102, 241, 0.82)",
        palette.indigo,
        true
    );

    const attCanvas = document.getElementById("teacherAttendanceChart");
    const attInfo = chartData.attendanceDistribution;
    if (attCanvas && attInfo && attInfo.total > 0) {
        new Chart(attCanvas, {
            type: "doughnut",
            data: {
                labels: attInfo.labels,
                datasets: [{
                    data: attInfo.values,
                    backgroundColor: [palette.green, palette.red, palette.amber],
                    borderWidth: 2,
                    borderColor: "#ffffff",
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                plugins: { legend: { position: "bottom" } },
            },
        });
    }
});
