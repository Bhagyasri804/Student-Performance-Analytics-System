document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("loginForm");
    if (!form) {
        return;
    }

    const identifierInput = document.getElementById("identifier");
    const passwordInput = document.getElementById("password");

    const getFeedbackElement = (input) => {
        const container = input.closest(".mb-3, .mb-4");
        return container ? container.querySelector(".invalid-feedback") : null;
    };

    const setFieldError = (input, message) => {
        const feedback = getFeedbackElement(input);
        if (message) {
            input.classList.add("is-invalid");
            input.setAttribute("aria-invalid", "true");
            if (feedback) {
                feedback.textContent = message;
            }
            return false;
        }
        input.classList.remove("is-invalid");
        input.removeAttribute("aria-invalid");
        if (feedback) {
            feedback.textContent = "";
        }
        return true;
    };

    const validateIdentifier = () => {
        if (!identifierInput.value.trim()) {
            return setFieldError(
                identifierInput,
                "Username or email address is required."
            );
        }
        return setFieldError(identifierInput, "");
    };

    const validatePassword = () => {
        if (!passwordInput.value) {
            return setFieldError(passwordInput, "Password is required.");
        }
        return setFieldError(passwordInput, "");
    };

    document.querySelectorAll(".toggle-password").forEach((button) => {
        button.addEventListener("click", () => {
            const targetId = button.getAttribute("data-target");
            const target = document.getElementById(targetId);
            if (!target) {
                return;
            }
            const isHidden = target.type === "password";
            target.type = isHidden ? "text" : "password";
            button.textContent = isHidden ? "Hide" : "Show";
            button.setAttribute(
                "aria-label",
                isHidden ? "Hide password" : "Show password"
            );
        });
    });

    identifierInput.addEventListener("input", validateIdentifier);
    passwordInput.addEventListener("input", validatePassword);

    form.addEventListener("submit", (event) => {
        const identifierValid = validateIdentifier();
        const passwordValid = validatePassword();

        if (!identifierValid || !passwordValid) {
            event.preventDefault();
            event.stopPropagation();

            const firstInvalid = form.querySelector(".is-invalid");
            if (firstInvalid) {
                firstInvalid.focus();
            }
        }
    });
});
