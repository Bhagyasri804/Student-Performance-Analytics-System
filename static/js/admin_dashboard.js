document.addEventListener("DOMContentLoaded", () => {
    const dataElement = document.getElementById("adminDashboardData");
    if (!dataElement || typeof Chart === "undefined") {
        return;
    }

    let chartData;
    try {
        chartData = JSON.parse(dataElement.textContent);
    } catch {
        return;
    }

    const palette = {
        primary: "#315fca",
        primarySoft: "rgba(49, 95, 202, 0.82)",
        indigo: "#6366f1",
        sky: "#0ea5e9",
        green: "#10b981",
        amber: "#f59e0b",
        red: "#ef4444",
        slate: "#64748b",
        grid: "#e2e8f0",
    };

    Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
    Chart.defaults.color = "#475569";

    const classCanvas = document.getElementById("classDistributionChart");
    const classInfo = chartData.classDistribution;
    if (classCanvas && classInfo && classInfo.labels.length > 0) {
        new Chart(classCanvas, {
            type: "bar",
            data: {
                labels: classInfo.labels,
                datasets: [{
                    label: "Students",
                    data: classInfo.values,
                    backgroundColor: palette.primarySoft,
                    borderColor: palette.primary,
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 56,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: { precision: 0 },
                        grid: { color: palette.grid },
                    },
                    x: {
                        grid: { display: false },
                    },
                },
            },
        });
    }

    const subjectCanvas = document.getElementById("subjectPerformanceChart");
    const subjectInfo = chartData.subjectPerformance;
    if (subjectCanvas && subjectInfo && subjectInfo.labels.length > 0) {
        new Chart(subjectCanvas, {
            type: "bar",
            data: {
                labels: subjectInfo.labels,
                datasets: [{
                    label: "Average (%)",
                    data: subjectInfo.values,
                    backgroundColor: "rgba(16, 185, 129, 0.82)",
                    borderColor: palette.green,
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 56,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (context) => `Average: ${context.parsed.y}%`,
                        },
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            callback: (value) => `${value}%`,
                        },
                        grid: { color: palette.grid },
                    },
                    x: {
                        grid: { display: false },
                    },
                },
            },
        });
    }

    const attendanceCanvas = document.getElementById("attendanceDistributionChart");
    const attendanceInfo = chartData.attendanceDistribution;
    if (attendanceCanvas && attendanceInfo && attendanceInfo.total > 0) {
        new Chart(attendanceCanvas, {
            type: "doughnut",
            data: {
                labels: attendanceInfo.labels,
                datasets: [{
                    data: attendanceInfo.values,
                    backgroundColor: [
                        palette.green,
                        palette.red,
                        palette.amber,
                    ],
                    borderWidth: 2,
                    borderColor: "#ffffff",
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                plugins: {
                    legend: {
                        position: "bottom",
                    },
                },
            },
        });
    }

    const trendCanvas = document.getElementById("performanceTrendChart");
    const trendInfo = chartData.performanceTrend;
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
                    pointHoverRadius: 6,
                    fill: true,
                    tension: 0.25,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            afterLabel: (context) => {
                                const count = trendInfo.counts[context.dataIndex];
                                return `Entries recorded: ${count}`;
                            },
                        },
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            callback: (value) => `${value}%`,
                        },
                        grid: { color: palette.grid },
                    },
                    x: {
                        grid: { display: false },
                    },
                },
            },
        });
    }
});
