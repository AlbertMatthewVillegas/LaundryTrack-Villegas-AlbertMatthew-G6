// Stop a double click from submitting a form twice, such as recording a payment.
document.addEventListener('submit', (event) => {
    if (event.target.method !== 'post') return;
    const buttons = event.target.querySelectorAll('button[type=submit]');
    setTimeout(() => buttons.forEach((button) => { button.disabled = true; }));
});
// Coming back with the browser's Back button must not leave buttons disabled.
window.addEventListener('pageshow', (event) => {
    if (event.persisted) document.querySelectorAll('button:disabled').forEach((button) => { button.disabled = false; });
});
