// Adds and removes service lines and previews the total. The server computes the saved prices.
(() => {
    const prices = JSON.parse(document.getElementById('service-prices').textContent);
    const list = document.getElementById('items');
    const template = document.getElementById('item-template');
    const totalForms = document.querySelector('[name$=-TOTAL_FORMS]');
    const peso = (centavos) => '₱' + (centavos / 100).toLocaleString('en-PH', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });
    const visibleRows = () => [...list.querySelectorAll('.item')].filter((row) => !row.hidden);

    function update() {
        let total = 0;
        let weight = 0;
        const rows = visibleRows();
        rows.forEach((row) => {
            const service = prices[row.querySelector('[name$=-service]').value];
            // Work in whole numbers: hundredths of a kilo times centavos, rounded half up.
            const hundredths = Math.round(Number(row.querySelector('[name$=-weight]').value || 0) * 100);
            const rate = service ? Math.round(Number(service.price) * 100) : 0;
            const subtotal = Math.floor((hundredths * rate + 50) / 100);
            row.querySelector('.subtotal').textContent = peso(subtotal);
            row.querySelector('.rate').textContent = service
                ? `${peso(rate)} per kg${service.minimum ? `, minimum ${service.minimum} kg` : ''}`
                : '';
            row.querySelector('.remove').hidden = rows.length === 1;
            total += subtotal;
            weight += hundredths;
        });
        document.getElementById('order-total').textContent = peso(total);
        document.getElementById('order-weight').textContent = `${(weight / 100).toFixed(2)} kg`;
    }

    document.getElementById('add-item').addEventListener('click', () => {
        const index = Number(totalForms.value);
        list.insertAdjacentHTML('beforeend', template.innerHTML.replaceAll('__prefix__', index));
        totalForms.value = index + 1;
        list.lastElementChild.querySelector('.delete-check').hidden = true;
        update();
        list.lastElementChild.querySelector('select').focus();
    });
    list.addEventListener('click', (event) => {
        if (!event.target.matches('.remove')) return;
        const row = event.target.closest('.item');
        row.querySelector('[name$=-DELETE]').checked = true;
        row.hidden = true;
        update();
    });
    list.addEventListener('input', update);

    // Narrow a long customer list by name or number.
    const select = document.getElementById('id_customer');
    const filter = document.getElementById('customer-filter');
    const options = [...select.options];
    const plain = (text) => text.toLowerCase().replace(/[-()]/g, '');
    filter.closest('.field').hidden = options.length < 9;
    filter.addEventListener('input', () => {
        const words = plain(filter.value).split(/\s+/).filter(Boolean);
        const chosen = select.value;
        const matches = options.filter((option) => {
            const text = plain(option.text);
            const joined = text.replace(/\s/g, '');
            return !option.value || words.every((word) => text.includes(word) || joined.includes(word));
        });
        select.replaceChildren(...matches);
        const only = words.length && matches.length === 2 ? matches[1].value : '';
        select.value = matches.some((option) => option.value === chosen) && chosen ? chosen : only;
    });
    filter.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') event.preventDefault();
    });

    // Rows marked for removal stay hidden when the form comes back with errors.
    list.querySelectorAll('.item').forEach((row) => {
        row.hidden = row.querySelector('[name$=-DELETE]').checked;
        row.querySelector('.delete-check').hidden = true;
    });
    document.querySelectorAll('.js-only').forEach((element) => { element.hidden = false; });
    update();
})();
