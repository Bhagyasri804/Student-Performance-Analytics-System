document.addEventListener("DOMContentLoaded", () => {
    const feedbackEl = document.getElementById("copyDetailsFeedback");
    const feedbackTextEl = feedbackEl
        ? feedbackEl.querySelector(".copy-feedback-message")
        : null;
    const feedbackCloseBtn = feedbackEl
        ? feedbackEl.querySelector("[data-copy-feedback-close]")
        : null;

    let hideTimer = null;
    const buttonResetTimers = new WeakMap();

    const hideFeedback = () => {
        if (hideTimer) {
            window.clearTimeout(hideTimer);
            hideTimer = null;
        }
        if (feedbackEl) {
            feedbackEl.classList.add("d-none");
        }
    };

    const showFeedback = (message, isError = false) => {
        if (!feedbackEl || !feedbackTextEl) {
            return;
        }
        if (hideTimer) {
            window.clearTimeout(hideTimer);
        }

        feedbackEl.classList.remove("alert-success", "alert-danger", "d-none");
        feedbackEl.classList.add(isError ? "alert-danger" : "alert-success");
        feedbackTextEl.textContent = message;

        hideTimer = window.setTimeout(hideFeedback, isError ? 5000 : 3000);
    };

    const setTemporaryButtonLabel = (button, text, successStyle) => {
        if (!button.dataset.originalLabel) {
            button.dataset.originalLabel = button.textContent.trim();
        }

        const existingTimer = buttonResetTimers.get(button);
        if (existingTimer) {
            window.clearTimeout(existingTimer);
        }

        button.textContent = text;
        button.classList.remove("btn-outline-secondary", "btn-outline-success", "btn-outline-danger");
        button.classList.add(successStyle ? "btn-outline-success" : "btn-outline-danger");

        const resetTimer = window.setTimeout(() => {
            button.textContent = button.dataset.originalLabel;
            button.classList.remove("btn-outline-success", "btn-outline-danger");
            button.classList.add("btn-outline-secondary");
            buttonResetTimers.delete(button);
        }, 2000);

        buttonResetTimers.set(button, resetTimer);
    };

    if (feedbackCloseBtn) {
        feedbackCloseBtn.addEventListener("click", hideFeedback);
    }

    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-copy-student]");
        if (!button) {
            return;
        }

        const name = (button.getAttribute("data-student-name") || "").trim();
        const roll = (button.getAttribute("data-student-roll") || "").trim();
        const className = (button.getAttribute("data-student-class") || "").trim();

        const detailsText = [
            `Name: ${name}`,
            `Roll Number: ${roll}`,
            `Class: ${className}`,
        ].join("\n");

        if (
            !navigator.clipboard
            || typeof navigator.clipboard.writeText !== "function"
        ) {
            showFeedback(
                "Clipboard access is unavailable in this browser context. Please copy the student details manually.",
                true
            );
            setTemporaryButtonLabel(button, "Copy Failed", false);
            return;
        }

        try {
            await navigator.clipboard.writeText(detailsText);
            showFeedback("Student details copied!", false);
            setTemporaryButtonLabel(button, "Copied!", true);
        } catch {
            showFeedback(
                "Unable to copy student details. Please allow clipboard permission and try again.",
                true
            );
            setTemporaryButtonLabel(button, "Copy Failed", false);
        }
    });
});
