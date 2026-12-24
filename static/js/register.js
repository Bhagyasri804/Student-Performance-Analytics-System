document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("registerForm");
    if (!form) {
        return;
    }

    const fullNameInput = document.getElementById("full_name");
    const emailInput = document.getElementById("email");
    const usernameInput = document.getElementById("username");
    const roleSelect = document.getElementById("role");
    const studentGroup = document.getElementById("studentLinkGroup");
    const studentSelect = document.getElementById("student_id");
    const passwordInput = document.getElementById("password");
    const confirmPasswordInput = document.getElementById("confirm_password");

    const emailPattern = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
    const usernamePattern = /^[A-Za-z0-9][A-Za-z0-9._-]{2,49}$/;
    const fullNameCharsPattern = /^[\p{L} .'-]+$/u;
    const hasLetterPattern = /\p{L}/u;
    const hasUpperPattern = /[A-Z]/;
    const hasLowerPattern = /[a-z]/;
    const hasDigitPattern = /\d/;
    const hasSpecialPattern = /[^A-Za-z0-9\s]/;

    const ruleElements = {
        length: document.getElementById("rule-length"),
        upper: document.getElementById("rule-upper"),
        lower: document.getElementById("rule-lower"),
        digit: document.getElementById("rule-digit"),
        special: document.getElementById("rule-special"),
    };

    const getFeedbackElement = (input) => {
        const container = input.closest(".mb-3, .mb-4");
        return container ? container.querySelector(".invalid-feedback") : null;
    };

    const setFieldError = (input, message) => {
        const feedback = getFeedbackElement(input);
        if (message) {
            input.classList.add("is-invalid");
            input.classList.remove("is-valid");
            input.setAttribute("aria-invalid", "true");
            if (feedback) {
                feedback.textContent = message;
            }
            return false;
        }
        input.classList.remove("is-invalid");
        input.classList.add("is-valid");
        input.removeAttribute("aria-invalid");
        if (feedback) {
            feedback.textContent = "";
        }
        return true;
    };

    const clearFieldState = (input) => {
        const feedback = getFeedbackElement(input);
        input.classList.remove("is-invalid", "is-valid");
        input.removeAttribute("aria-invalid");
        if (feedback) {
            feedback.textContent = "";
        }
    };

    const toggleStudentSection = () => {
        const isStudent = roleSelect.value === "Student";
        studentGroup.classList.toggle("d-none", !isStudent);

        if (studentSelect) {
            studentSelect.disabled = !isStudent;
            studentSelect.required = isStudent;
            if (!isStudent) {
                studentSelect.value = "";
                clearFieldState(studentSelect);
            }
        }
    };

    const updatePasswordRules = (password) => {
        const checks = {
            length: password.length >= 8 && password.length <= 128,
            upper: hasUpperPattern.test(password),
            lower: hasLowerPattern.test(password),
            digit: hasDigitPattern.test(password),
            special: hasSpecialPattern.test(password),
        };

        Object.entries(checks).forEach(([key, met]) => {
            const el = ruleElements[key];
            if (el) {
                el.classList.toggle("rule-met", met);
            }
        });

        return checks;
    };

    const validateFullName = () => {
        const value = fullNameInput.value.trim();
        if (!value) {
            return setFieldError(fullNameInput, "Full name is required.");
        }
        if (
            value.length < 2 ||
            value.length > 100 ||
            !hasLetterPattern.test(value) ||
            !fullNameCharsPattern.test(value)
        ) {
            return setFieldError(
                fullNameInput,
                "Full name must be 2–100 characters and contain only letters, spaces, periods, hyphens, or apostrophes."
            );
        }
        return setFieldError(fullNameInput, "");
    };

    const validateEmail = () => {
        const value = emailInput.value.trim();
        if (!value) {
            return setFieldError(emailInput, "Email address is required.");
        }
        if (value.length > 150 || !emailPattern.test(value)) {
            return setFieldError(emailInput, "Please enter a valid email address.");
        }
        return setFieldError(emailInput, "");
    };

    const validateUsername = () => {
        const value = usernameInput.value.trim();
        if (!value) {
            return setFieldError(usernameInput, "Username is required.");
        }
        if (!usernamePattern.test(value)) {
            return setFieldError(
                usernameInput,
                "Username must be 3–50 characters, start with a letter or number, and contain only letters, numbers, dots, underscores, or hyphens."
            );
        }
        return setFieldError(usernameInput, "");
    };

    const validateRole = () => {
        const value = roleSelect.value;
        const selectedOption = roleSelect.options[roleSelect.selectedIndex];

        if (!value) {
            return setFieldError(roleSelect, "Please select a role.");
        }
        if (selectedOption && selectedOption.disabled) {
            return setFieldError(
                roleSelect,
                "Only an existing authorized Admin can create Admin accounts."
            );
        }
        return setFieldError(roleSelect, "");
    };

    const validateStudentLink = () => {
        if (roleSelect.value !== "Student") {
            return true;
        }
        if (!studentSelect) {
            return false;
        }
        if (!studentSelect.value) {
            return setFieldError(
                studentSelect,
                "Please select an existing student record to link this account."
            );
        }
        return setFieldError(studentSelect, "");
    };

    const validatePassword = () => {
        const value = passwordInput.value;
        const checks = updatePasswordRules(value);

        if (!value) {
            return setFieldError(passwordInput, "Password is required.");
        }
        if (!value.trim()) {
            return setFieldError(passwordInput, "Password cannot consist only of spaces.");
        }
        if (!checks.length) {
            return setFieldError(passwordInput, "Password must be between 8 and 128 characters.");
        }
        if (!checks.upper || !checks.lower || !checks.digit || !checks.special) {
            return setFieldError(
                passwordInput,
                "Password must include at least one uppercase letter, one lowercase letter, one number, and one special character."
            );
        }
        return setFieldError(passwordInput, "");
    };

    const validateConfirmPassword = () => {
        const value = confirmPasswordInput.value;
        if (!value) {
            return setFieldError(confirmPasswordInput, "Please confirm your password.");
        }
        if (value !== passwordInput.value) {
            return setFieldError(confirmPasswordInput, "Passwords do not match.");
        }
        return setFieldError(confirmPasswordInput, "");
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

    fullNameInput.addEventListener("input", validateFullName);
    emailInput.addEventListener("input", validateEmail);
    usernameInput.addEventListener("input", validateUsername);
    roleSelect.addEventListener("change", () => {
        toggleStudentSection();
        validateRole();
    });
    if (studentSelect) {
        studentSelect.addEventListener("change", validateStudentLink);
    }
    passwordInput.addEventListener("input", () => {
        validatePassword();
        if (confirmPasswordInput.value) {
            validateConfirmPassword();
        }
    });
    confirmPasswordInput.addEventListener("input", validateConfirmPassword);

    form.addEventListener("submit", (event) => {
        const results = [
            validateFullName(),
            validateEmail(),
            validateUsername(),
            validateRole(),
            validateStudentLink(),
            validatePassword(),
            validateConfirmPassword(),
        ];

        if (results.includes(false)) {
            event.preventDefault();
            event.stopPropagation();

            const firstInvalid = form.querySelector(".is-invalid");
            if (firstInvalid) {
                firstInvalid.focus();
            }
        }
    });

    toggleStudentSection();
    updatePasswordRules(passwordInput.value);
});
