document.addEventListener("DOMContentLoaded", () => {
        const body = document.body;
        body.classList.remove("is-preload");
        const toggle = document.querySelector(".site-menu-toggle");
        const nav = document.querySelector("#site-primary-nav");
        if (!toggle || !nav) return;
        const mobile = window.matchMedia("(max-width: 960px)");
        let open = false;
        const render = () => {
                toggle.hidden = !mobile.matches;
                nav.hidden = mobile.matches && !open;
                toggle.setAttribute("aria-expanded", String(!nav.hidden));
        };
        const close = (returnFocus) => {
                open = false;
                render();
                if (returnFocus && mobile.matches) toggle.focus();
        };
        toggle.addEventListener("click", () => { open = !open; render(); });
        const escape = (event) => {
                if (event.key === "Escape" && mobile.matches && open) {
                        event.preventDefault();
                        close(true);
                }
        };
        nav.addEventListener("keydown", escape);
        toggle.addEventListener("keydown", escape);
        nav.querySelectorAll("a").forEach((link) => {
                link.addEventListener("click", () => {
                        const url = new URL(link.href);
                        const target = url.pathname === location.pathname && url.hash
                                ? document.getElementById(decodeURIComponent(url.hash.slice(1))) : null;
                        if (mobile.matches && target) {
                                target.setAttribute("tabindex", "-1");
                                target.focus({ preventScroll: true });
                        }
                        close(false);
                });
        });
        mobile.addEventListener("change", () => {
                const focusWillHide = mobile.matches && nav.contains(document.activeElement);
		const toggleWillHide = !mobile.matches && document.activeElement === toggle;
                open = false;
                render();
                if (focusWillHide) toggle.focus();
		if (toggleWillHide) nav.querySelector("a")?.focus();
        });
        render();
});
