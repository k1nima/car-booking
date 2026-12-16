document.addEventListener("DOMContentLoaded", () => {
    const burgerBtn = document.getElementById("burgerBtn");
    const navLinks = document.getElementById("navLinks");
    if (burgerBtn && navLinks) {
        burgerBtn.addEventListener("click", () => {
            navLinks.classList.toggle("open");
        });
    }

    // Динамічний розрахунок вартості на сторінці бронювання з атрибутів послуг
    const bookingForm = document.getElementById("bookingForm");
    if (bookingForm) {
        const carSizeSelect = document.getElementById("carSize");
        const visitDateInput = document.getElementById("visitDate");
        const visitTimeSelect = document.getElementById("visitTime");
        const sumService = document.getElementById("sumService");
        const sumCar = document.getElementById("sumCar");
        const sumDateTime = document.getElementById("sumDateTime");
        const sumPrice = document.getElementById("sumPrice");

        function updateSummary() {
            const selectedRadio = bookingForm.querySelector('input[name="service_name"]:checked');
            const carSize = carSizeSelect ? carSizeSelect.value : "Середнє авто";
            let price = 0;

            if (selectedRadio) {
                if (sumService) sumService.textContent = selectedRadio.value;
                if (carSize === "Мале авто") {
                    price = parseInt(selectedRadio.dataset.small || "0", 10);
                } else if (carSize === "Велике авто") {
                    price = parseInt(selectedRadio.dataset.large || "0", 10);
                } else {
                    price = parseInt(selectedRadio.dataset.medium || "0", 10);
                }
            }

            if (sumCar) sumCar.textContent = carSize;
            if (sumPrice) sumPrice.textContent = `${price} грн`;

            if (sumDateTime && visitDateInput && visitTimeSelect) {
                const dateVal = visitDateInput.value || "Оберіть дату";
                sumDateTime.textContent = `${dateVal} о ${visitTimeSelect.value}`;
            }
        }

        bookingForm.addEventListener("change", updateSummary);
        updateSummary();
    }
});
