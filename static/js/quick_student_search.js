document.addEventListener("DOMContentLoaded", () => {
    const container = document.querySelector("[data-quick-search]");
    if (!container) {
        return;
    }

    const input = container.querySelector("#quickStudentSearch");
    const clearBtn = container.querySelector("[data-quick-search-clear]");
    const dropdown = container.querySelector("#quickStudentResults");
    const endpoint = container.getAttribute("data-search-url");

    if (!input || !dropdown || !endpoint) {
        return;
    }

    let debounceTimer = null;
    let activeController = null;
    let activeIndex = -1;
    let currentOptions = [];

    const setExpanded = (expanded) => {
        input.setAttribute("aria-expanded", expanded ? "true" : "false");
        dropdown.classList.toggle("d-none", !expanded);
        if (!expanded) {
            activeIndex = -1;
            input.setAttribute("aria-activedescendant", "");
        }
    };

    const updateClearButton = () => {
        if (!clearBtn) {
            return;
        }
        clearBtn.classList.toggle("d-none", input.value.length === 0);
    };

    const clearHighlight = () => {
        currentOptions.forEach((opt) => {
            opt.classList.remove("active");
            opt.setAttribute("aria-selected", "false");
        });
    };

    const setActiveIndex = (index) => {
        if (!currentOptions.length) {
            activeIndex = -1;
            input.setAttribute("aria-activedescendant", "");
            return;
        }
        clearHighlight();
        activeIndex = (index + currentOptions.length) % currentOptions.length;
        const activeOption = currentOptions[activeIndex];
        activeOption.classList.add("active");
        activeOption.setAttribute("aria-selected", "true");
        input.setAttribute("aria-activedescendant", activeOption.id);
        activeOption.scrollIntoView({ block: "nearest" });
    };

    const showStatusMessage = (message, isError = false) => {
        dropdown.textContent = "";
        currentOptions = [];
        activeIndex = -1;
        input.setAttribute("aria-activedescendant", "");

        const li = document.createElement("li");
        li.className = isError
            ? "quick-search-empty text-danger"
            : "quick-search-empty text-secondary";
        li.setAttribute("role", "status");
        li.textContent = message;
        dropdown.appendChild(li);
        setExpanded(true);
    };

    const renderResults = (results) => {
        dropdown.textContent = "";
        currentOptions = [];
        activeIndex = -1;
        input.setAttribute("aria-activedescendant", "");

        if (!results.length) {
            showStatusMessage("No students found.");
            return;
        }

        results.forEach((student, idx) => {
            const li = document.createElement("li");
            li.id = `quick-student-option-${idx}`;
            li.className = "quick-search-option";
            li.setAttribute("role", "option");
            li.setAttribute("aria-selected", "false");

            const link = document.createElement("a");
            link.href = student.url;
            link.className = "quick-search-link";
            link.tabIndex = -1;

            const nameSpan = document.createElement("span");
            nameSpan.className = "fw-semibold text-truncate";
            nameSpan.textContent = student.name;

            const rollSpan = document.createElement("span");
            rollSpan.className = "badge text-bg-light text-secondary border flex-shrink-0";
            rollSpan.textContent = student.roll_number;

            link.appendChild(nameSpan);
            link.appendChild(rollSpan);
            li.appendChild(link);
            dropdown.appendChild(li);
            currentOptions.push(li);
        });

        setExpanded(true);
    };

    const performSearch = async (rawQuery) => {
        const query = rawQuery.trim();
        if (!query) {
            if (activeController) {
                activeController.abort();
                activeController = null;
            }
            dropdown.textContent = "";
            currentOptions = [];
            setExpanded(false);
            return;
        }

        if (activeController) {
            activeController.abort();
        }
        activeController = new AbortController();
        showStatusMessage("Searching...");

        try {
            const url = `${endpoint}?q=${encodeURIComponent(query)}`;
            const response = await fetch(url, {
                method: "GET",
                credentials: "same-origin",
                cache: "no-store",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                },
                signal: activeController.signal,
            });

            if (response.redirected && response.url.includes("/auth/login")) {
                window.location.assign(response.url);
                return;
            }

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const data = await response.json();
            renderResults(Array.isArray(data.results) ? data.results : []);
        } catch (error) {
            if (error && error.name === "AbortError") {
                return;
            }
            showStatusMessage(
                "Unable to search students right now. Please try again.",
                true
            );
        } finally {
            activeController = null;
        }
    };

    const resetSearch = (refocus = false) => {
        window.clearTimeout(debounceTimer);
        if (activeController) {
            activeController.abort();
            activeController = null;
        }
        input.value = "";
        updateClearButton();
        dropdown.textContent = "";
        currentOptions = [];
        setExpanded(false);
        if (refocus) {
            input.focus();
        }
    };

    input.addEventListener("input", () => {
        updateClearButton();
        window.clearTimeout(debounceTimer);
        debounceTimer = window.setTimeout(() => {
            performSearch(input.value);
        }, 180);
    });

    input.addEventListener("focus", () => {
        if (input.value.trim() && dropdown.children.length > 0) {
            setExpanded(true);
        }
    });

    input.addEventListener("keydown", (event) => {
        const isOpen = !dropdown.classList.contains("d-none");

        if (event.key === "ArrowDown") {
            if (!isOpen && input.value.trim()) {
                performSearch(input.value);
                return;
            }
            if (currentOptions.length) {
                event.preventDefault();
                setActiveIndex(activeIndex + 1);
            }
        } else if (event.key === "ArrowUp") {
            if (currentOptions.length) {
                event.preventDefault();
                setActiveIndex(activeIndex - 1);
            }
        } else if (event.key === "Enter") {
            if (isOpen && activeIndex >= 0 && currentOptions[activeIndex]) {
                event.preventDefault();
                const link = currentOptions[activeIndex].querySelector("a");
                if (link) {
                    window.location.assign(link.href);
                }
            } else if (isOpen && currentOptions.length === 1) {
                event.preventDefault();
                const link = currentOptions[0].querySelector("a");
                if (link) {
                    window.location.assign(link.href);
                }
            } else {
                event.preventDefault();
                window.clearTimeout(debounceTimer);
                performSearch(input.value);
            }
        } else if (event.key === "Escape") {
            if (isOpen) {
                event.preventDefault();
                setExpanded(false);
            } else if (input.value) {
                event.preventDefault();
                resetSearch(true);
            }
        }
    });

    if (clearBtn) {
        clearBtn.addEventListener("click", () => resetSearch(true));
    }

    document.addEventListener("click", (event) => {
        if (!container.contains(event.target)) {
            setExpanded(false);
        }
    });

    updateClearButton();
});
