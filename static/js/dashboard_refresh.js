document.addEventListener("DOMContentLoaded", () => {
    const refreshButton = document.querySelector("[data-dashboard-refresh]");
    if (!refreshButton) {
        return;
    }

    const icon = refreshButton.querySelector(".refresh-icon");
    const spinner = refreshButton.querySelector(".refresh-spinner");
    const label = refreshButton.querySelector(".refresh-label");
    const errorAlert = document.getElementById("dashboardRefreshError");
    const errorMessage = errorAlert
        ? errorAlert.querySelector(".refresh-error-message")
        : null;
    const errorClose = errorAlert
        ? errorAlert.querySelector("[data-refresh-error-close]")
        : null;

    let isRefreshing = false;

    const setLoading = (loading) => {
        isRefreshing = loading;
        refreshButton.disabled = loading;
        refreshButton.setAttribute("aria-busy", loading ? "true" : "false");

        if (icon) {
            icon.classList.toggle("d-none", loading);
        }
        if (spinner) {
            spinner.classList.toggle("d-none", !loading);
        }
        if (label) {
            label.textContent = loading ? "Refreshing..." : "Refresh";
        }
    };

    const showError = (message) => {
        if (!errorAlert) {
            return;
        }
        if (errorMessage) {
            errorMessage.textContent = message;
        }
        errorAlert.classList.remove("d-none");
    };

    const hideError = () => {
        if (errorAlert) {
            errorAlert.classList.add("d-none");
        }
    };

    if (errorClose) {
        errorClose.addEventListener("click", hideError);
    }

    // Ensure button is reset cleanly when navigating back via browser cache (bfcache).
    window.addEventListener("pageshow", () => {
        setLoading(false);
    });

    refreshButton.addEventListener("click", async () => {
        if (isRefreshing || refreshButton.disabled) {
            return;
        }

        hideError();
        setLoading(true);

        const controller = new AbortController();
        const timeoutId = window.setTimeout(() => controller.abort(), 15000);

        try {
            const response = await fetch(window.location.href, {
                method: "GET",
                credentials: "same-origin",
                cache: "no-store",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                },
                signal: controller.signal,
            });

            if (response.redirected && response.url.includes("/auth/login")) {
                window.location.assign(response.url);
                return;
            }

            if (!response.ok) {
                throw new Error(
                    `Unable to refresh dashboard data (HTTP ${response.status}). Please try again.`
                );
            }

            // Reload current dashboard URL so fresh server-rendered metrics and charts load cleanly.
            window.location.reload();
        } catch (error) {
            setLoading(false);
            if (error && error.name === "AbortError") {
                showError("Dashboard refresh timed out. Please check your connection and try again.");
            } else if (error && error.message && error.message.startsWith("Unable to refresh")) {
                showError(error.message);
            } else {
                showError("Unable to refresh dashboard data. Please check your connection and try again.");
            }
        } finally {
            window.clearTimeout(timeoutId);
        }
    });
});
