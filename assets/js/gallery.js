document.addEventListener("DOMContentLoaded", () => {
    const dialog = document.querySelector(".preview-dialog");
    if (!dialog || typeof dialog.showModal !== "function") return;
    const image = dialog.querySelector(".dialog-image");
    const caption = dialog.querySelector(".dialog-caption");
    const close = dialog.querySelector(".dialog-close");
    let opener;
    document.querySelectorAll(".gallery-open").forEach(link => {
        link.addEventListener("click", event => {
            event.preventDefault();
            opener = link;
            image.src = link.href;
            image.alt = link.querySelector("img").alt;
            caption.textContent = link.closest("figure").querySelector("figcaption").textContent;
            dialog.showModal();
            close.focus();
        });
    });
    close.addEventListener("click", () => dialog.close());
    dialog.addEventListener("keydown", event => {
        // This image dialog has one interactive control. Keep both Tab directions
        // on it; the browser continues to own the native Escape/cancel behavior.
        if (event.key === "Tab") {
            event.preventDefault();
            close.focus();
        }
    });
    dialog.addEventListener("close", () => {
        if (opener && opener.isConnected) opener.focus();
    });
});
