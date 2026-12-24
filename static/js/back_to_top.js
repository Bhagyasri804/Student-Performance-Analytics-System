document.addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector("[data-back-to-top]");
    if (!button) {
        return;
    }

    const SHOW_THRESHOLD = 300;
    const reducedMotionQuery = window.matchMedia
        ? window.matchMedia("(prefers-reduced-motion: reduce)")
        : null;

    let ticking = false;

    const getScrollTop = () => (
        window.scrollY
        || document.documentElement.scrollTop
        || document.body.scrollTop
        || 0
    );

    const updateVisibility = () => {
        const shouldShow = getScrollTop() >= SHOW_THRESHOLD;
        button.classList.toggle("is-visible", shouldShow);
        button.setAttribute("aria-hidden", shouldShow ? "false" : "true");
        ticking = false;
    };

    const onScroll = () => {
        if (!ticking) {
            window.requestAnimationFrame(updateVisibility);
            ticking = true;
        }
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("pageshow", updateVisibility);

    button.addEventListener("click", () => {
        const prefersReducedMotion = Boolean(
            reducedMotionQuery && reducedMotionQuery.matches
        );
        window.scrollTo({
            top: 0,
            behavior: prefersReducedMotion ? "auto" : "smooth",
        });
    });

    // Set initial visibility based on current scroll position.
    updateVisibility();
});
