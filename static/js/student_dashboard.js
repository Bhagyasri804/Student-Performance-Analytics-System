document.addEventListener("DOMContentLoaded", () => {
    const dataEl = document.getElementById("studentDashboardData");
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

    const renderPercentBar = (canvasId, info, bg, border) => {
        const canvas = document.getElementById(canvasId);
        if (!canvas || !info || !info.labels.length) {
            return;
        }
        new Chart(canvas, {
            type: "bar",
            data: {
                labels: info.labels,
                datasets: [{
                    label: "Average (%)",
                    data: info.values,
                    backgroundColor: bg,
                    borderColor: border,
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
                        max: 100,
                        ticks: { callback: (v) => `${v}%` },
                        grid: { color: palette.grid },
                    },
                    x: { grid: { display: false } },
                },
            },
        });
    };

    renderPercentBar(
        "studentSubjectChart",
        chartData.subjectPerformance,
        "rgba(49, 95, 202, 0.82)",
        palette.primary
    );
    renderPercentBar(
        "studentExamChart",
        chartData.examPerformance,
        "rgba(16, 185, 129, 0.82)",
        palette.green
    );

    const attCanvas = document.getElementById("studentAttendanceChart");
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

    const trendCanvas = document.getElementById("studentProgressChart");
    const trendInfo = chartData.progressTrend;
    if (trendCanvas && trendInfo && trendInfo.supported) {
        new Chart(trendCanvas, {
            type: "line",
            data: {
                labels: trendInfo.labels,
                datasets: [{
                    label: "Average (%)",
                    data: trendInfo.values,
                    borderColor: palette.indigo,
                    backgroundColor: "rgba(99, 102, 241, 0.14)",
                    borderWidth: 2.5,
                    pointRadius: 4,
                    fill: true,
                    tension: 0.25,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    y: {
                        beginAtZero: true,
                        max: 100,
                        ticks: { callback: (v) => `${v}%` },
                        grid: { color: palette.grid },
                    },
                    x: { grid: { display: false } },
                },
            },
        });
    }
});
