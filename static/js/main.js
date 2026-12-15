document.addEventListener("DOMContentLoaded", () => {
    // 1. Мобільне бургер-меню
    const burgerBtn = document.getElementById("burgerBtn");
    const navLinks = document.getElementById("navLinks");
    if (burgerBtn && navLinks) {
        burgerBtn.addEventListener("click", () => {
            navLinks.classList.toggle("is-open");
        });
    }

    // 2. Динамічний підрахунок ціни на сторінці /booking
    const serviceRadios = document.querySelectorAll('input[name="service_id"]');
    const carTypeSelect = document.getElementById("carType");
    const dateInput = document.getElementById("bookingDate");
    const timeSelect = document.getElementById("bookingTime");

    function updateSummary() {
        const selectedRadio = document.querySelector('input[name="service_id"]:checked');
        if (!selectedRadio || !carTypeSelect) return;

        const basePrice = parseInt(selectedRadio.dataset.price || "0", 10);
        const serviceName = selectedRadio.dataset.title || "";
        const selectedOption = carTypeSelect.options[carTypeSelect.selectedIndex];
        const extraPrice = parseInt(selectedOption.dataset.extra || "0", 10);

        document.getElementById("sumService").textContent = serviceName;
        document.getElementById("sumCar").textContent = carTypeSelect.value;
        document.getElementById("sumDateTime").textContent = `${dateInput.value} о ${timeSelect.value}`;
        document.getElementById("sumPrice").textContent = `${basePrice + extraPrice} грн`;
    }

    serviceRadios.forEach((r) => r.addEventListener("change", updateSummary));
    if (carTypeSelect) carTypeSelect.addEventListener("change", updateSummary);
    if (dateInput) dateInput.addEventListener("change", updateSummary);
    if (timeSelect) timeSelect.addEventListener("change", updateSummary);
    updateSummary();

    // 3. Модальне вікно підтвердження видалення в адмінці
    const modal = document.getElementById("deleteModal");
    const modalText = document.getElementById("deleteModalText");
    const bookingIdInput = document.getElementById("deleteBookingId");
    const cancelBtn = document.getElementById("cancelDeleteBtn");

    document.querySelectorAll(".js-delete-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            bookingIdInput.value = btn.dataset.id;
            modalText.textContent = `Видалити запис #${btn.dataset.id} (${btn.dataset.client})?`;
            modal.hidden = false;
            document.body.style.overflow = "hidden";
        });
    });

    if (cancelBtn && modal) {
        cancelBtn.addEventListener("click", () => {
            modal.hidden = true;
            document.body.style.overflow = "";
        });
    }
});
